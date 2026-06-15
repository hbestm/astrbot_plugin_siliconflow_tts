# 硅基流动 CosyVoice TTS - AstrBot 插件

通过硅基流动 CosyVoice2 API 实现高质量文本转语音，在群聊/私聊中直接发送语音消息。

## 功能

- ✅ `/tts <文本>` — 将文本转为语音并发送
- ✅ `/tts_voice <音色名>` — 切换预置音色
- ✅ `/tts_voices` — 列出所有可用音色
- ✅ `/tts_clone <音色名>` — 通过参考音频创建自定义音色（声音克隆）
- ✅ 自动 TTS（可选，开启后 AI 回复自动转为语音）
- ✅ 支持 8 种预置中英文音色
- ✅ 支持声音克隆（上传参考音频即可复刻音色）
- ✅ 长文本自动分段

## 安装

### 通过插件市场（待上架）

在 AstrBot WebUI → 插件市场 → 搜索 "硅基流动" 安装。

### 手动安装

1. 在 AstrBot 的 `plugins/` 目录下克隆仓库：
```bash
cd plugins/
git clone https://github.com/hbestm/astrbot_plugin_siliconflow_tts
```

2. 重启 AstrBot 或在 WebUI 中启用插件。

## 配置

安装后在 AstrBot WebUI → 插件 → 硅基流动 CosyVoice TTS 中配置：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| API Key | 硅基流动 API Key（必填） | - |
| API 端点 | API 地址 | https://api.siliconflow.cn/v1 |
| 模型 | TTS 模型 | FunAudioLLM/CosyVoice2-0.5B |
| 音色 | 默认音色 | anna |
| 音频格式 | 输出格式 (mp3/opus/wav/pcm) | mp3 |
| 语速 | 0.25~4.0 | 1.0 |
| 音量增益 | -10~10 | 0 |
| 自动 TTS | @回复时自动转语音 | 关闭 |
| 自动 TTS 最大长度 | 超过此长度不自动转语音 | 200 |

## 获取 API Key

1. 注册 [硅基流动](https://cloud.siliconflow.cn/)
2. 前往 [API Keys 页面](https://cloud.siliconflow.cn/me/account/ak) 创建
3. 填写到插件配置中

## 预置音色

| 音色名 | 说明 |
|--------|------|
| alex | Alex（男声） |
| anna | Anna（女声） |
| bella | Bella（女声） |
| benjamin | Benjamin（男声） |
| charles | Charles（男声） |
| claire | Claire（女声） |
| david | David（男声） |
| diana | Diana（女声） |

## 声音克隆

1. 准备一段 3~30 秒的参考音频（mp3/wav）
2. 发送 `/tts_clone 我的音色名`，同时附带参考音频
3. 使用 `/tts_voice 我的音色名` 切换后即可使用

## 注意事项

- 需要有效的硅基流动 API Key
- 硅基流动 CosyVoice2 服务按字符计费，请关注账户余额
- 长文本会自动分段生成，每段不超过 `max_text_length` 字符
- 语音文件为临时文件，发送后自动清理

## License

MIT
