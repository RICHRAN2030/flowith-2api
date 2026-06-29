# flowith-2api

将 [flowith.io](https://flowith.io) 转换为 OpenAI 兼容 API，支持聊天和图片生成。

Windows 双击即用，无需 Docker。

## 功能

- **聊天补全** — `/v1/chat/completions`，流式输出
- **图片生成** — `/v1/images/generations`，支持多种生图模型
- **模型列表** — `/v1/models`
- **OpenAI 兼容** — 可直接对接 ChatBox、NextChat、LobeChat、沉浸式翻译等客户端

## 快速开始

### 1. 安装 Python

需要 [Python 3.10+](https://www.python.org/downloads/)，安装时勾选 "Add to PATH"。

### 2. 下载项目

```bash
git clone https://github.com/RICHRAN2030/flowith-2api.git
cd flowith-2api
```

### 3. 配置 Token

双击 `refresh_token.bat`，按提示操作：

1. 浏览器打开 [flowith.io](https://flowith.io) 并登录
2. 按 F12 → Console，粘贴以下代码回车：
   ```js
   copy(JSON.parse(localStorage.getItem('sb-server-auth-token')).access_token)
   ```
3. 回到脚本窗口按任意键，token 自动写入 `.env`

### 4. 启动

双击 `start.bat`，首次会自动安装依赖。看到以下信息即启动成功：

```
聊天接口: http://localhost:8088/v1/chat/completions
生图接口: http://localhost:8088/v1/images/generations
模型列表: http://localhost:8088/v1/models
```

## 客户端配置

在支持 OpenAI API 的客户端中填写：

| 配置项 | 值 |
|--------|-----|
| API 地址 | `http://localhost:8088/v1` |
| API Key | `.env` 文件中的 `API_MASTER_KEY` |
| 模型 | 见下方列表 |

## 可用模型

### 聊天模型

`flowith-gpt-5.5` · `flowith-gpt-5.5-pro` · `flowith-gpt-5.4` · `flowith-gpt-5.4-pro` · `flowith-gpt-5.4-mini` · `flowith-gpt-4.1` · `flowith-gpt-oss-120b` · `flowith-claude-opus-4.8` · `flowith-claude-opus-4.7` · `flowith-claude-4.6-sonnet` · `flowith-claude-haiku-4.5` · `flowith-gemini-3.5-flash` · `flowith-gemini-3.1-pro-preview` · `flowith-gemini-3-flash-preview` · `flowith-gemini-2.5-pro` · `flowith-deepseek-v4-pro` · `flowith-deepseek-v4-flash` · `flowith-grok-4.3` · `flowith-kimi-k2.5` · `flowith-minimax-m3` · `flowith-minimax-m2.5`

### 生图模型

`flowith-gpt-image-1` · `flowith-gpt-image-2` · `flowith-gemini-3.1-flash-image` · `flowith-gemini-3-pro-image` · `flowith-gemini-2.5-flash-image` · `flowith-flux-2` · `flowith-flux.1-kontext-max` · `flowith-flux.1-kontext-pro` · `flowith-recraft-v4` · `flowith-recraft-v3` · `flowith-reve` · `flowith-seedream-5-0-260128` · `flowith-seedream-v4.5` · `flowith-wan-25-preview` · `flowith-z-image-turbo`

## API 示例

### 聊天

```bash
curl http://localhost:8088/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"flowith-gpt-5.5","messages":[{"role":"user","content":"你好"}],"stream":true}'
```

### 生图

```bash
curl http://localhost:8088/v1/images/generations \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"flowith-gpt-image-1","prompt":"一只可爱的猫咪","n":1,"size":"1024x1024"}'
```

## 配置说明

所有配置在 `.env` 文件中（首次运行从 `.env.example` 复制）：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `API_MASTER_KEY` | 访问本服务的密钥 | 自动生成 |
| `FLOWITH_AUTH_TOKEN` | flowith 登录凭证 | 空 |
| `PORT` | 服务端口 | 8088 |
| `IMAGE_POLL_TIMEOUT` | 生图最长等待秒数 | 120 |

## Token 刷新

Token 有效期约 24 小时。过期后双击 `refresh_token.bat` 刷新，然后重启服务。

## 技术栈

- FastAPI + uvicorn（API 服务）
- cloudscraper（绕过 Cloudflare）
- Supabase JWT 认证

## 项目结构

```
flowith-2api/
├── start.bat / start.ps1         # 启动脚本
├── refresh_token.bat / .ps1      # Token 刷新脚本
├── main.py                       # 入口
├── .env.example                  # 配置模板
├── requirements.txt              # 依赖
├── 使用说明.md                    # 详细使用文档
└── app/
    ├── core/config.py            # 配置
    ├── providers/
    │   ├── base_provider.py      # 基类
    │   └── flowith_provider.py   # 核心逻辑
    └── utils/sse_utils.py        # SSE 工具
```

## 致谢

基于 [lza6/flowith-2api](https://github.com/lza6/flowith-2api) 改写，去除 Docker 依赖，修复接口端点，新增生图支持。

## 许可

Apache 2.0
