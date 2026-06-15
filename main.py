"""
AstrBot 插件：硅基流动 CosyVoice TTS

通过硅基流动 CosyVoice2 API 实现高质量文本转语音。
支持：
- /tts <文本> 指令转语音
- /tts_voice <音色名> 切换音色
- /tts_voices 列出可用音色
- 自动 TTS（可选，开启后 AI 回复自动转语音）
- 声音克隆（通过上传参考音频）
"""

import asyncio
import base64
import os
import re
import tempfile
from pathlib import Path
from typing import List, Optional

import aiohttp
from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import (
    Image,
    Plain,
    Record,
    Reply,
)
from astrbot.api.provider import LLMResponse
from astrbot.api.star import Context, Star

PLUGIN_NAME = "astrbot_plugin_siliconflow_tts"

# CosyVoice2-0.5B 预置音色
PRESET_VOICES = [
    "alex", "anna", "bella", "benjamin",
    "charles", "claire", "david", "diana",
]

# 音色展示名称映射
VOICE_DISPLAY = {
    "alex": "Alex（男声）",
    "anna": "Anna（女声）",
    "bella": "Bella（女声）",
    "benjamin": "Benjamin（男声）",
    "charles": "Charles（男声）",
    "claire": "Claire（女声）",
    "david": "David（男声）",
    "diana": "Diana（女声）",
}


class SiliconFlowTTSPlugin(Star):
    def __init__(self, context: Context, config: dict = None):
        super().__init__(context)
        self.config = config or {}

        # API 配置
        provider_settings = self.config.get("provider_settings", {})
        self.api_key = provider_settings.get("api_key", "")
        self.base_url = provider_settings.get("base_url", "https://api.siliconflow.cn/v1")
        self.model = provider_settings.get("model", "FunAudioLLM/CosyVoice2-0.5B")

        # TTS 参数
        tts_settings = self.config.get("tts_settings", {})
        self.voice_name = tts_settings.get("voice", "anna")
        self.response_format = tts_settings.get("response_format", "mp3")
        self.speed = tts_settings.get("speed", 1.0)
        self.gain = tts_settings.get("gain", 0)
        self.max_text_length = tts_settings.get("max_text_length", 500)

        # 触发设置
        trigger_settings = self.config.get("trigger_settings", {})
        self.auto_tts_on_at_reply = trigger_settings.get("auto_tts_on_at_reply", False)
        self.auto_tts_max_length = trigger_settings.get("auto_tts_max_length", 200)

        # 用户自定义音色缓存（运行时内存）
        self._custom_voices = {}

        # 检查 API Key
        if not self.api_key:
            logger.warning(f"[{PLUGIN_NAME}] API Key 未配置，请先在插件设置中填写硅基流动 API Key")

        logger.info(
            f"[{PLUGIN_NAME}] 已加载: model={self.model}, "
            f"voice={self.voice_name}, format={self.response_format}"
        )

    def _get_voice_id(self, voice_name: str) -> str:
        """获取完整的音色 ID"""
        return f"{self.model}:{voice_name}"

    async def _tts_request(self, text: str, voice_name: str = None) -> Optional[bytes]:
        """调用硅基流动 TTS API"""
        if not self.api_key:
            return None

        voice = voice_name or self.voice_name
        voice_id = self._get_voice_id(voice)

        # 检查是否有自定义音色
        references = None
        if voice in self._custom_voices:
            ref = self._custom_voices[voice]
            references = [{"audio": ref["audio"], "text": ref.get("text", "")}]

        url = f"{self.base_url.rstrip('/')}/audio/speech"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "input": text,
            "voice": voice_id,
            "response_format": self.response_format,
            "speed": self.speed,
            "gain": self.gain,
            "stream": False,
        }
        if references:
            payload["references"] = references
            del payload["voice"]  # voice 和 references 互斥

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=120) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        logger.error(
                            f"[{PLUGIN_NAME}] TTS 请求失败: status={resp.status}, "
                            f"body={error_text[:500]}"
                        )
                        return None
                    return await resp.read()
        except asyncio.TimeoutError:
            logger.error(f"[{PLUGIN_NAME}] TTS 请求超时")
            return None
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] TTS 请求异常: {e}")
            return None

    async def _save_audio_to_temp(self, audio_data: bytes) -> Optional[str]:
        """将音频数据保存为临时文件，返回文件路径"""
        try:
            suffix = f".{self.response_format}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
                f.write(audio_data)
                return f.name
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 保存音频文件失败: {e}")
            return None

    async def _send_tts_message(
        self, event: AstrMessageEvent, text: str, voice_name: str = None
    ) -> bool:
        """发送 TTS 语音消息"""
        audio_data = await self._tts_request(text, voice_name)
        if not audio_data:
            await event.send(MessageChain().message("语音生成失败，请检查配置或稍后重试。"))
            return False

        file_path = await self._save_audio_to_temp(audio_data)
        if not file_path:
            await event.send(MessageChain().message("音频文件保存失败。"))
            return False

        try:
            record = Record(file=file_path)
            await event.send(MessageChain().message(record))
            return True
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 发送语音消息失败: {e}")
            await event.send(
                MessageChain().message(f"发送语音失败: {e}")
            )
            return False
        finally:
            # 清理临时文件
            try:
                if file_path and os.path.exists(file_path):
                    os.unlink(file_path)
            except Exception:
                pass

    async def _split_long_text(self, text: str) -> List[str]:
        """将长文本按句子分段"""
        if len(text) <= self.max_text_length:
            return [text]

        segments = []
        # 按句号、问号、感叹号、换行符分段
        sentences = re.split(r"(?<=[。！？\n!?])", text)
        current = ""
        for sentence in sentences:
            if not sentence.strip():
                continue
            if len(current + sentence) > self.max_text_length:
                if current:
                    segments.append(current.strip())
                current = sentence
            else:
                current += sentence
        if current:
            segments.append(current.strip())
        return segments if segments else [text[: self.max_text_length]]

    # ─── 指令处理 ─────────────────────────────────────────────

    @filter.command("tts")
    async def tts_command(self, event: AstrMessageEvent):
        """将文本转为语音 /tts <文本>"""
        text = event.get_message_str().removeprefix("/tts").strip()
        if not text:
            # 如果有回复消息，取被回复的消息内容
            reply_text = await self._get_reply_text(event)
            if reply_text:
                text = reply_text
            else:
                await event.send(
                    MessageChain().message(
                        "用法: /tts <文本>\n"
                        "或回复一条消息发送 /tts"
                    )
                )
                return

        segments = await self._split_long_text(text)
        if len(segments) > 1:
            await event.send(
                MessageChain().message(f"🔄 文本较长，将分段生成 {len(segments)} 段语音...")
            )
        else:
            await event.send(MessageChain().message("🔄 正在生成语音..."))

        for i, segment in enumerate(segments):
            ok = await self._send_tts_message(event, segment)
            if not ok:
                await event.send(
                    MessageChain().message(f"⚠️ 第 {i+1} 段语音生成失败")
                )
                break
            # 多段之间稍等避免消息频率限制
            if len(segments) > 1:
                await asyncio.sleep(0.5)

    @filter.command("tts_voice")
    async def tts_voice_command(self, event: AstrMessageEvent):
        """切换音色 /tts_voice <音色名>"""
        args = event.get_message_str().removeprefix("/tts_voice").strip().split()
        if not args:
            current_display = VOICE_DISPLAY.get(self.voice_name, self.voice_name)
            await event.send(
                MessageChain().message(
                    f"当前音色: {current_display}\n"
                    f"用法: /tts_voice <音色名>\n"
                    f"可用音色: {', '.join(PRESET_VOICES)}"
                )
            )
            return

        voice = args[0].lower()
        if voice not in PRESET_VOICES and voice not in self._custom_voices:
            await event.send(
                MessageChain().message(
                    f"未知音色: {voice}\n可用音色: {', '.join(PRESET_VOICES)}"
                )
            )
            return

        old_voice = self.voice_name
        self.voice_name = voice
        display = VOICE_DISPLAY.get(voice, voice)
        await event.send(
            MessageChain().message(f"✅ 音色已切换: {display}")
        )
        logger.info(f"[{PLUGIN_NAME}] 音色切换: {old_voice} -> {voice}")

    @filter.command("tts_voices")
    async def tts_voices_command(self, event: AstrMessageEvent):
        """列出可用音色"""
        lines = ["📢 可用预置音色："]
        for v in PRESET_VOICES:
            display = VOICE_DISPLAY.get(v, v)
            marker = " ⬅️ 当前" if v == self.voice_name else ""
            lines.append(f"  - {v:12s} {display}{marker}")

        if self._custom_voices:
            lines.append("")
            lines.append("🎤 自定义音色：")
            for v in self._custom_voices:
                marker = " ⬅️ 当前" if v == self.voice_name else ""
                lines.append(f"  - {v}{marker}")

        await event.send(MessageChain().message("\n".join(lines)))

    @filter.command("tts_clone")
    async def tts_clone_command(self, event: AstrMessageEvent):
        """声音克隆 /tts_clone <音色名> (需附带参考音频)"""
        # 获取参数
        text = event.get_message_str().removeprefix("/tts_clone").strip()
        parts = text.split(maxsplit=1)
        if not parts:
            await event.send(
                MessageChain().message(
                    "用法: /tts_clone <音色名>\n"
                    "请同时发送一条包含参考音频的消息（回复或附带音频文件）"
                )
            )
            return

        voice_name = parts[0].lower()

        # 尝试从消息中提取音频/从回复中提取
        audio_data = await self._extract_audio_from_message(event)
        if not audio_data:
            await event.send(
                MessageChain().message(
                    "未检测到参考音频。请：\n"
                    "1. 回复一条包含语音的消息\n"
                    "2. 或直接发送附带音频文件的消息"
                )
            )
            return

        # 将音频转为 base64
        audio_b64 = base64.b64encode(audio_data).decode("utf-8")
        mime_type = self._detect_audio_mime(audio_data)

        self._custom_voices[voice_name] = {
            "audio": f"data:{mime_type};base64,{audio_b64}",
            "text": "",
        }

        await event.send(
            MessageChain().message(
                f"✅ 自定义音色 '{voice_name}' 已注册！\n"
                f"使用 /tts_voice {voice_name} 切换后即可使用"
            )
        )

    # ─── 自动 TTS 处理 ────────────────────────────────────────

    async def _get_reply_text(self, event: AstrMessageEvent) -> Optional[str]:
        """获取被回复消息的文本内容"""
        try:
            components = event.get_message().chain
            for comp in components:
                if isinstance(comp, Reply):
                    return comp.message_str or None
        except Exception:
            pass
        return None

    async def _extract_audio_from_message(
        self, event: AstrMessageEvent
    ) -> Optional[bytes]:
        """从消息中提取音频数据"""
        try:
            components = event.get_message().chain
            # 先检查消息本身
            for comp in components:
                if hasattr(comp, "file") and comp.file:
                    # 尝试读取音频文件
                    file_path = comp.file
                    if os.path.exists(file_path):
                        with open(file_path, "rb") as f:
                            return f.read()
                    # 如果是 URL，尝试下载
                    if file_path.startswith(("http://", "https://")):
                        async with aiohttp.ClientSession() as session:
                            async with session.get(file_path, timeout=30) as resp:
                                if resp.status == 200:
                                    return await resp.read()

            # 检查回复中的音频
            for comp in components:
                if isinstance(comp, Reply):
                    if hasattr(comp, "chain"):
                        for sub_comp in comp.chain:
                            if hasattr(sub_comp, "file") and sub_comp.file:
                                file_path = sub_comp.file
                                if os.path.exists(file_path):
                                    with open(file_path, "rb") as f:
                                        return f.read()
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 提取音频失败: {e}")
        return None

    def _detect_audio_mime(self, audio_data: bytes) -> str:
        """检测音频 MIME 类型"""
        if audio_data[:4] == b"RIFF":
            return "audio/wav"
        if audio_data[:3] == b"ID3":
            return "audio/mp3"
        if audio_data[:4] == b"OggS":
            return "audio/opus"
        return "audio/mp3"

    # ─── 装饰器处理（监听 AI 回复） ──────────────────────────

    @filter.on_llm_response()
    async def on_llm_response(self, event: AstrMessageEvent, response: LLMResponse):
        """监听 LLM 回复，满足条件时自动转语音"""
        if not self.auto_tts_on_at_reply:
            return

        # 从 LLMResponse 中提取回复文本
        if not response.result_chain:
            return
        text = response.result_chain.get_plain_text()
        if not text or len(text) > self.auto_tts_max_length:
            return

        # 避免重复触发（已经通过指令生成了语音）
        if text.startswith("/"):
            return

        # 生成语音并发送
        await self._send_tts_message(event, text)
