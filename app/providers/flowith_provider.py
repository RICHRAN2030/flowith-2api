import re
import time
import logging
import uuid
import json
import base64
import threading
import cloudscraper
from queue import Empty, Queue
from typing import Dict, Any, AsyncGenerator, Optional

from fastapi import HTTPException
from fastapi.responses import StreamingResponse, JSONResponse

from app.core.config import settings
from app.providers.base_provider import BaseProvider
from app.utils.sse_utils import create_sse_data, create_chat_completion_chunk, DONE_CHUNK

logger = logging.getLogger(__name__)

FLOWITH_DOMAIN = "flowith.io"
EDGE_BASE = "https://edge.flowith.io"


class FlowithProvider(BaseProvider):
    def __init__(self):
        self.scraper = cloudscraper.create_scraper()
        self.chat_api_url = f"{EDGE_BASE}/completion"
        self.image_api_url = f"{EDGE_BASE}/image_gen/async"

    def _get_auth_token(self) -> str:
        if not settings.FLOWITH_AUTH_TOKEN:
            raise HTTPException(
                status_code=500,
                detail="未配置 FLOWITH_AUTH_TOKEN。请在 .env 中设置（从浏览器 localStorage 的 sb-server-auth-token 获取 access_token）。"
            )
        auth_token = settings.FLOWITH_AUTH_TOKEN.strip()
        payload = self._decode_jwt_payload(auth_token)
        exp = payload.get("exp")
        if isinstance(exp, int) and exp <= int(time.time()):
            raise HTTPException(
                status_code=401,
                detail="FLOWITH_AUTH_TOKEN 已过期。请运行 refresh_token.bat 刷新 token，然后重启服务。"
            )
        return auth_token

    async def chat_completion(self, request_data: Dict[str, Any]) -> StreamingResponse:
        model_name = request_data.get("model", settings.DEFAULT_MODEL)
        if self._is_image_model(model_name):
            return await self._chat_image_generation(request_data)

        async def stream_generator() -> AsyncGenerator[bytes, None]:
            request_id = f"chatcmpl-{uuid.uuid4()}"

            try:
                payload = self._prepare_chat_payload(request_data)
                headers = self._prepare_chat_headers()

                logger.info(f"发起聊天请求到 {self.chat_api_url}")
                response = self.scraper.post(
                    self.chat_api_url,
                    headers=headers,
                    json=payload,
                    stream=True,
                    timeout=settings.API_REQUEST_TIMEOUT
                )
                response.raise_for_status()

                for line in response.iter_lines():
                    if not line:
                        continue
                    try:
                        chunk_content = line.decode('utf-8')
                        chunk = create_chat_completion_chunk(request_id, model_name, chunk_content)
                        yield create_sse_data(chunk)
                    except Exception as line_error:
                        logger.warning(f"无法处理流中的行: {line}. 错误: {line_error}")
                        continue

                final_chunk = create_chat_completion_chunk(request_id, model_name, "", "stop")
                yield create_sse_data(final_chunk)
                yield DONE_CHUNK

            except Exception as e:
                logger.error(f"处理流时发生错误: {e}", exc_info=True)
                error_message = f"内部服务器错误: {str(e)}"
                error_chunk = create_chat_completion_chunk(request_id, model_name, error_message, "stop")
                yield create_sse_data(error_chunk)
                yield DONE_CHUNK

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    async def _chat_image_generation(self, request_data: Dict[str, Any]) -> StreamingResponse:
        async def stream_generator() -> AsyncGenerator[bytes, None]:
            request_id = f"chatcmpl-{uuid.uuid4()}"
            model_name = request_data.get("model", settings.DEFAULT_IMAGE_MODEL)

            try:
                image_request = self._prepare_image_request_from_chat(request_data)
                logger.info(f"聊天接口收到生图模型，转为生图请求: model={model_name}")
                response = await self.image_generation(image_request)
                body = json.loads(response.body.decode("utf-8"))
                content = self._format_image_chat_content(body.get("data", []))
                yield create_sse_data(create_chat_completion_chunk(request_id, model_name, content))
                yield create_sse_data(create_chat_completion_chunk(request_id, model_name, "", "stop"))
                yield DONE_CHUNK
            except HTTPException as e:
                error_message = f"生图失败: {e.detail}"
                yield create_sse_data(create_chat_completion_chunk(request_id, model_name, error_message, "stop"))
                yield DONE_CHUNK
            except Exception as e:
                logger.error(f"聊天接口转生图失败: {e}", exc_info=True)
                error_message = f"生图失败: {str(e)}"
                yield create_sse_data(create_chat_completion_chunk(request_id, model_name, error_message, "stop"))
                yield DONE_CHUNK

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    async def image_generation(self, request_data: Dict[str, Any]) -> JSONResponse:
        auth_token = self._get_auth_token()

        prompt = request_data.get("prompt", "")
        n = request_data.get("n", 1)
        model = request_data.get("model", settings.DEFAULT_IMAGE_MODEL)
        response_format = request_data.get("response_format", "url")

        upstream_model = model.replace("flowith-", "")
        image_options = self._resolve_image_options(request_data, upstream_model)

        image_urls = []
        for i in range(n):
            url = self._generate_single_image(
                auth_token=auth_token,
                model=upstream_model,
                prompt=prompt,
                aspect_ratio=image_options["aspect_ratio"],
                image_size=image_options["image_size"],
                quality=image_options["quality"],
                reference_image_urls=image_options["reference_image_urls"],
            )
            if url:
                image_urls.append(url)

        if not image_urls:
            raise HTTPException(status_code=500, detail="生图失败：未能获取到图片结果。请检查 FLOWITH_AUTH_TOKEN 是否有效。")

        data_items = []
        for url in image_urls:
            item = {"revised_prompt": prompt}
            if response_format == "b64_json":
                try:
                    img_resp = self.scraper.get(url, timeout=30)
                    img_resp.raise_for_status()
                    b64 = base64.b64encode(img_resp.content).decode('utf-8')
                    item["b64_json"] = b64
                except Exception as img_err:
                    logger.warning(f"下载图片转 b64 失败: {img_err}, 回退到 URL")
                    item["url"] = url
            else:
                item["url"] = url
            data_items.append(item)

        return JSONResponse(content={
            "created": int(time.time()),
            "data": data_items
        })

    def _is_image_model(self, model_name: str) -> bool:
        model = str(model_name or "")
        normalized = model if model.startswith("flowith-") else f"flowith-{model}"
        return normalized in settings.KNOWN_IMAGE_MODELS

    def _prepare_image_request_from_chat(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        image_request = {
            "model": request_data.get("model", settings.DEFAULT_IMAGE_MODEL),
            "prompt": request_data.get("prompt") or self._extract_prompt_from_messages(request_data.get("messages")),
            "n": request_data.get("n", 1),
            "response_format": "url",
        }
        if "size" in request_data:
            image_request["size"] = request_data["size"]
        for key in (
            "aspect_ratio",
            "ratio",
            "image_size",
            "resolution",
            "quality",
            "styleUrls",
            "style_urls",
            "reference_image_urls",
            "reference_images",
            "image_urls",
            "images",
            "messages",
        ):
            if key in request_data:
                image_request[key] = request_data[key]
        return image_request

    def _extract_prompt_from_messages(self, messages: Any) -> str:
        if not isinstance(messages, list):
            return ""
        for message in reversed(messages):
            if not isinstance(message, dict) or message.get("role") != "user":
                continue
            prompt = self._extract_text_from_message_content(message.get("content"))
            if prompt:
                return prompt
        return ""

    def _extract_text_from_message_content(self, content: Any) -> str:
        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return ""
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
        return "\n".join(parts)

    def _format_image_chat_content(self, data_items: Any) -> str:
        if not isinstance(data_items, list) or not data_items:
            return "生图完成，但没有拿到图片链接。"

        lines = []
        for index, item in enumerate(data_items, start=1):
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if isinstance(url, str) and url:
                lines.append(f"![生成图片 {index}]({url})\n\n{url}")
        return "\n\n".join(lines) if lines else "生图完成，但没有拿到图片链接。"

    def _resolve_image_options(self, request_data: Dict[str, Any], model: str) -> Dict[str, Any]:
        prompt = str(request_data.get("prompt") or "")
        prompt_aspect_ratio, prompt_image_size = self._image_options_from_prompt(prompt)
        size = self._clean_image_option(request_data.get("size"))
        explicit_aspect_ratio = self._clean_image_option(
            request_data.get("aspect_ratio") or request_data.get("ratio")
        )
        explicit_image_size = self._clean_image_option(
            request_data.get("image_size") or request_data.get("resolution")
        )

        size_aspect_ratio, size_image_size = self._image_options_from_size(size or "")
        aspect_ratio = explicit_aspect_ratio or prompt_aspect_ratio or size_aspect_ratio or "1:1"
        image_size = explicit_image_size or prompt_image_size or size_image_size

        if model == "gpt-image-2":
            image_size = None
        elif not image_size:
            image_size = "1k"

        return {
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
            "quality": self._clean_image_option(request_data.get("quality")),
            "reference_image_urls": self._extract_reference_image_urls_from_request(request_data),
        }

    def _image_options_from_prompt(self, prompt: str) -> tuple:
        text = prompt or ""
        dimension_match = re.search(r"(\d{3,5})\s*[xX×*]\s*(\d{3,5})", text)
        dimension_aspect_ratio = None
        dimension_image_size = None
        if dimension_match:
            width = int(dimension_match.group(1))
            height = int(dimension_match.group(2))
            dimension_aspect_ratio = self._aspect_ratio_from_dimensions(width, height)
            dimension_image_size = self._image_size_from_dimension(width, height)

        ratio_match = re.search(r"(?<!\d)(\d{1,2})\s*(?:[:：]|比)\s*(\d{1,2})(?!\d)", text)
        ratio = None
        if ratio_match:
            width = int(ratio_match.group(1))
            height = int(ratio_match.group(2))
            if width > 0 and height > 0:
                ratio = f"{width}:{height}"

        lower_text = text.lower()
        word_ratio = None
        if any(word in lower_text for word in ("竖图", "竖版", "纵向", "手机壁纸", "portrait")):
            word_ratio = "9:16"
        elif any(word in lower_text for word in ("横图", "横版", "宽屏", "landscape")):
            word_ratio = "16:9"
        elif any(word in lower_text for word in ("方图", "正方形", "头像", "logo", "icon")):
            word_ratio = "1:1"

        resolution_match = re.search(r"(?<![a-zA-Z0-9])([1-9])\s*[kKＫｋ](?![a-zA-Z0-9])", text)
        image_size = f"{resolution_match.group(1)}k" if resolution_match else dimension_image_size
        return ratio or word_ratio or dimension_aspect_ratio, image_size

    def _image_options_from_size(self, size: str) -> tuple:
        normalized = (size or "").strip().lower()
        if not normalized:
            return "1:1", "1k"

        dimension_match = re.fullmatch(r"(\d+)\s*x\s*(\d+)", normalized)
        if dimension_match:
            width = int(dimension_match.group(1))
            height = int(dimension_match.group(2))
            return self._aspect_ratio_from_dimensions(width, height), "1k"

        if re.fullmatch(r"\d+\s*:\s*\d+", normalized):
            return normalized.replace(" ", ""), None

        return None, normalized

    def _image_size_from_dimension(self, width: int, height: int) -> str:
        longest_edge = max(width, height)
        if longest_edge <= 1280:
            return "1k"
        if longest_edge <= 2300:
            return "2k"
        if longest_edge <= 4600:
            return "4k"
        return "8k"

    def _aspect_ratio_from_dimensions(self, width: int, height: int) -> str:
        if width <= 0 or height <= 0:
            return "1:1"

        ratio = width / height
        common_ratios = [
            ("1:1", 1.0),
            ("16:9", 16 / 9),
            ("9:16", 9 / 16),
            ("4:3", 4 / 3),
            ("3:4", 3 / 4),
            ("3:2", 3 / 2),
            ("2:3", 2 / 3),
        ]
        return min(common_ratios, key=lambda item: abs(item[1] - ratio))[0]

    def _clean_image_option(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    def _extract_reference_image_urls_from_request(self, request_data: Dict[str, Any]) -> list:
        urls = []
        for key in (
            "styleUrls",
            "style_urls",
            "reference_image_urls",
            "reference_images",
            "image_urls",
            "images",
        ):
            self._collect_reference_image_urls(request_data.get(key), urls)
        self._collect_reference_image_urls_from_messages(request_data.get("messages"), urls)
        return list(dict.fromkeys(urls))

    def _collect_reference_image_urls_from_messages(self, messages: Any, urls: list) -> None:
        if not isinstance(messages, list):
            return
        for message in messages:
            if not isinstance(message, dict):
                continue
            self._collect_reference_image_urls(message.get("content"), urls)

    def _collect_reference_image_urls(self, value: Any, urls: list) -> None:
        if value is None:
            return
        if isinstance(value, str):
            if value.startswith(("http://", "https://")):
                urls.append(value)
            return
        if isinstance(value, list):
            for item in value:
                self._collect_reference_image_urls(item, urls)
            return
        if isinstance(value, dict):
            for key in ("url", "src", "href"):
                self._collect_reference_image_urls(value.get(key), urls)
            image_url = value.get("image_url")
            if isinstance(image_url, dict):
                self._collect_reference_image_urls(image_url.get("url"), urls)
            else:
                self._collect_reference_image_urls(image_url, urls)

    def _generate_single_image(
        self,
        auth_token: str,
        model: str,
        prompt: str,
        aspect_ratio: str,
        image_size: Optional[str],
        quality: Optional[str] = None,
        reference_image_urls: Optional[list] = None,
    ) -> Optional[str]:
        node_id = str(uuid.uuid4())
        conv_id = str(uuid.uuid4())
        user_id = self._get_user_id_from_token(auth_token)
        events: Queue = Queue()
        connected = threading.Event()
        stop_event = threading.Event()
        threads = [
            threading.Thread(
                target=self._read_user_event_stream,
                args=(auth_token, user_id, "stream", events, connected, stop_event),
                daemon=True,
            ),
            threading.Thread(
                target=self._read_user_event_stream,
                args=(auth_token, user_id, "sse", events, connected, stop_event),
                daemon=True,
            ),
        ]

        for thread in threads:
            thread.start()
        connected.wait(timeout=10)

        payload = self._prepare_image_payload(
            model=model,
            prompt=prompt,
            node_id=node_id,
            conv_id=conv_id,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            quality=quality,
            reference_image_urls=reference_image_urls,
        )
        headers = self._prepare_image_headers(auth_token)
        logger.info(f"发起异步生图请求: model={model}, nodeId={node_id}")

        try:
            response = self.scraper.post(
                self.image_api_url,
                headers=headers,
                json=payload,
                timeout=45,
            )
            if not response.ok:
                logger.error(f"生图提交失败: status={response.status_code}, body={response.text[:1000]}")
                return None

            logger.info(f"生图请求已提交: {response.text[:500]}")
            deadline = time.time() + settings.IMAGE_POLL_TIMEOUT
            while time.time() < deadline:
                try:
                    event = events.get(timeout=1)
                except Empty:
                    continue

                url = self._extract_image_url_from_event(event, node_id)
                if url:
                    logger.info(f"收到生图结果: nodeId={node_id}, url={url}")
                    return url

                error = self._extract_image_error_from_event(event, node_id)
                if error:
                    logger.error(f"生图任务失败: nodeId={node_id}, error={error}")
                    return None

            logger.error(f"生图超时: nodeId={node_id}, workflow 未在 {settings.IMAGE_POLL_TIMEOUT}s 内返回结果")
            return None

        except Exception as e:
            logger.error(f"异步生图失败: {e}", exc_info=True)
            return None
        finally:
            stop_event.set()

    def _prepare_image_payload(
        self,
        model: str,
        prompt: str,
        node_id: str,
        conv_id: str,
        aspect_ratio: str,
        image_size: Optional[str],
        quality: Optional[str] = None,
        reference_image_urls: Optional[list] = None,
    ) -> Dict[str, Any]:
        payload = {
            "target_feature": "image_generation",
            "model": model,
            "nodeId": node_id,
            "convId": conv_id,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        if aspect_ratio:
            payload["aspect_ratio"] = aspect_ratio
        if image_size and model != "gpt-image-2":
            payload["image_size"] = image_size
        if quality:
            payload["quality"] = quality
        if reference_image_urls:
            payload["styleUrls"] = reference_image_urls
        return payload

    def _prepare_image_headers(self, auth_token: str) -> Dict[str, str]:
        return {
            "Accept": "*/*",
            "Content-Type": "application/json",
            "Authorization": auth_token,
            "responseType": "stream",
            "Origin": f"https://{FLOWITH_DOMAIN}",
            "Referer": f"https://{FLOWITH_DOMAIN}/",
        }

    def _read_user_event_stream(
        self,
        auth_token: str,
        user_id: str,
        stream_name: str,
        events: Queue,
        connected: threading.Event,
        stop_event: threading.Event,
    ) -> None:
        scraper = cloudscraper.create_scraper()
        headers = {
            "Accept": "text/event-stream",
            "Authorization": auth_token,
            "Origin": f"https://{FLOWITH_DOMAIN}",
            "Referer": f"https://{FLOWITH_DOMAIN}/",
        }
        url = f"{EDGE_BASE}/user_stream/{stream_name}?user_id={user_id}"

        try:
            response = scraper.get(
                url,
                headers=headers,
                stream=True,
                timeout=(10, settings.IMAGE_POLL_TIMEOUT + 30),
            )
            if not response.ok:
                logger.warning(f"SSE 连接失败: {stream_name}, status={response.status_code}, body={response.text[:300]}")
                return

            lines = []
            for raw_line in response.iter_lines(decode_unicode=True):
                if stop_event.is_set():
                    break
                line = raw_line.decode("utf-8", errors="ignore") if isinstance(raw_line, bytes) else raw_line
                if line == "":
                    event = self._parse_sse_event(lines)
                    lines = []
                    if event is None:
                        continue
                    if isinstance(event, dict) and event.get("status") == "connected":
                        connected.set()
                    events.put(event)
                    continue
                lines.append(line)
        except Exception as exc:
            logger.warning(f"SSE 读取中断: {stream_name}, error={exc}")

    def _parse_sse_event(self, lines: list) -> Optional[Any]:
        if not lines:
            return None
        data_lines = []
        for line in lines:
            if line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if not data_lines:
            return None
        data = "\n".join(data_lines).strip()
        if not data:
            return None
        try:
            return json.loads(data)
        except json.JSONDecodeError:
            return data

    def _extract_image_url_from_event(self, event: Any, node_id: str) -> Optional[str]:
        if isinstance(event, dict) and isinstance(event.get("data"), dict):
            nested = self._extract_image_url_from_event(event["data"], node_id)
            if nested:
                return nested

        raw = self._event_to_text(event)
        if node_id not in raw:
            return None

        if isinstance(event, dict):
            generated_file = event.get("generatedFile")
            if isinstance(generated_file, dict) and generated_file.get("status") == "ready":
                url = generated_file.get("url")
                if isinstance(url, str) and url:
                    return url

            for key in ("result", "url", "value"):
                url = self._first_image_url(event.get(key))
                if url:
                    return url

        return self._first_image_url(raw)

    def _extract_image_error_from_event(self, event: Any, node_id: str) -> Optional[str]:
        raw = self._event_to_text(event)
        if node_id not in raw or not isinstance(event, dict):
            return None
        if isinstance(event.get("data"), dict):
            nested = self._extract_image_error_from_event(event["data"], node_id)
            if nested:
                return nested
        status = event.get("status")
        event_type = event.get("type")
        if event_type == "error" or status == "failed":
            return str(event.get("error") or event.get("message") or raw[:500])
        return None

    def _event_to_text(self, event: Any) -> str:
        if isinstance(event, str):
            return event
        try:
            return json.dumps(event, ensure_ascii=False)
        except TypeError:
            return str(event)

    def _first_image_url(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        text = self._event_to_text(value)
        urls = re.findall(r'https?://[^\s"\'<>\]\)]+', text)
        if not urls:
            return None
        for url in urls:
            lower = url.lower()
            if "r2.flowith.net" in lower or lower.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
                return url
        return urls[0]

    def _decode_jwt_payload(self, token: str) -> Dict[str, Any]:
        raw_token = token[7:].strip() if token.lower().startswith("bearer ") else token
        parts = raw_token.split(".")
        if len(parts) < 2:
            return {}
        payload = parts[1]
        payload += "=" * ((4 - len(payload) % 4) % 4)
        try:
            decoded = base64.urlsafe_b64decode(payload.encode("utf-8"))
            result = json.loads(decoded)
            return result if isinstance(result, dict) else {}
        except Exception:
            return {}

    def _get_user_id_from_token(self, token: str) -> str:
        user_id = self._decode_jwt_payload(token).get("sub")
        if not isinstance(user_id, str) or not user_id:
            raise HTTPException(status_code=500, detail="无法从 FLOWITH_AUTH_TOKEN 中读取用户 ID。请刷新 token 后重试。")
        return user_id

    def _prepare_chat_headers(self) -> Dict[str, str]:
        auth_token = self._get_auth_token()
        return {
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Authorization": auth_token,
            "Content-Type": "application/json",
            "Origin": f"https://{FLOWITH_DOMAIN}",
            "Referer": f"https://{FLOWITH_DOMAIN}/",
            "responsetype": "stream",
        }

    def _prepare_chat_payload(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        messages = request_data.get("messages", [])
        api_model_name = request_data.get("model", settings.DEFAULT_MODEL)
        upstream_model = api_model_name.replace("flowith-", "")

        return {
            "stream": True,
            "model": upstream_model,
            "messages": messages,
            "nodeId": str(uuid.uuid4()),
            "convId": str(uuid.uuid4()),
            "target_feature": "text_completion",
        }

    async def get_models(self) -> JSONResponse:
        now = int(time.time())
        all_models = []
        for name in settings.KNOWN_MODELS:
            all_models.append({"id": name, "object": "model", "created": now, "owned_by": "flowith", "type": "chat"})
        for name in settings.KNOWN_IMAGE_MODELS:
            all_models.append({"id": name, "object": "model", "created": now, "owned_by": "flowith", "type": "image"})
        return JSONResponse(content={"object": "list", "data": all_models})
