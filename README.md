# ComfyUI Image to Video (mv) Web

本项目提供一个本地优先的网页服务：上传一张图片，调用 ComfyUI `Image to Video (mv)` 工作流，生成视频并下载。

## 1. 安装

```bash
cd comfyui-web
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 2. 配置

复制 `.env.example` 为 `.env` 并按需修改，关键参数：

- `COMFY_BASE_URL`：ComfyUI 服务地址
- `COMFY_WORKFLOW_TEMPLATE`：mv 工作流模板路径
- `COMFY_INPUT_DIR`：ComfyUI `input` 目录，用于放置上传图片
- `COMFY_INPUT_NODE_ID` / `COMFY_SAMPLER_NODE_ID` / `COMFY_SAVE_NODE_ID`：节点映射

注意：模板默认路径是 `data/workflows/image_to_video_mv.template.json`，你需要替换成自己的完整 mv 工作流模板，并确认节点 ID 对齐。

## 3. 启动

确保 ComfyUI 已运行，然后执行：

```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

访问 `http://127.0.0.1:8000`。

## 4. 测试

```bash
pytest
```
