"""Telegram channel adapter (ch13) — `python-telegram-bot`, long polling.

Port of `src/channel-telegram.ts` (grammY):

- inbound text  -> a :class:`ChannelMessage` carrying `text`;
- inbound photo -> the largest `PhotoSize`, downloaded and base64-encoded into
  `image_base64` + `image_mime`, so the orchestrator can hand Anthropic a
  vision content block (§13.10.1 acceptance (c));
- outbound      -> `msg.reply(text)` wraps the chat reply.

`python-telegram-bot` is an **optional extra** (`uv sync --extra telegram`).
The import lives inside :func:`load_telegram_ext` rather than at module scope,
so this module — and the whole test suite — imports and runs with the extra
absent. Without it, and without `TELEGRAM_BOT_TOKEN`, the CLI channel is simply
the only channel registered.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
from typing import Any

from agent_types import ChannelMessage, ImageMime

ChannelHandler = Callable[[ChannelMessage], Awaitable[None]]

INSTALL_HINT = (
    "python-telegram-bot is not installed. Install the optional extra with: "
    "uv sync --extra telegram"
)

DEFAULT_PHOTO_PROMPT = "Describe this image."


def load_telegram_ext() -> Any | None:
    """The `telegram.ext` module, or `None` when the extra is not installed."""
    try:
        import telegram.ext
    except ImportError:
        return None
    return telegram.ext


def mime_from_path(path: str) -> ImageMime:
    """Telegram names the file; the extension decides the Anthropic media type."""
    lower = path.lower()
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".gif"):
        return "image/gif"
    if lower.endswith(".webp"):
        return "image/webp"
    return "image/jpeg"


async def fetch_photo(bot: Any, file_id: str) -> tuple[str, ImageMime] | None:
    """Download a photo and return `(base64, mime)`; `None` if it cannot be had."""
    try:
        telegram_file = await bot.get_file(file_id)
        payload = await telegram_file.download_as_bytearray()
    except Exception:  # noqa: BLE001 - a missing photo degrades to a text-only turn
        return None
    return base64.b64encode(bytes(payload)).decode("ascii"), mime_from_path(
        telegram_file.file_path or ""
    )


def _to_message(update: Any, text: str, image: tuple[str, ImageMime] | None) -> ChannelMessage:
    async def reply(body: str) -> None:
        await update.message.reply_text(body)

    return ChannelMessage(
        from_id=str(update.effective_user.id if update.effective_user else "unknown"),
        channel="telegram",
        session_id=str(update.effective_chat.id),
        text=text,
        reply=reply,
        image_base64=image[0] if image else None,
        image_mime=image[1] if image else None,
    )


def build_application(token: str, handle: ChannelHandler, ext: Any) -> Any:
    """Wire the two update handlers onto a long-polling Application."""

    async def on_text(update: Any, _context: Any) -> None:
        await handle(_to_message(update, update.message.text, None))

    async def on_photo(update: Any, _context: Any) -> None:
        largest = update.message.photo[-1]  # PTB orders smallest -> largest
        image = await fetch_photo(update.get_bot(), largest.file_id)
        caption = update.message.caption or DEFAULT_PHOTO_PROMPT
        await handle(_to_message(update, caption, image))

    application = ext.Application.builder().token(token).build()
    filters = ext.filters
    application.add_handler(ext.MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(ext.MessageHandler(filters.PHOTO, on_photo))
    return application


async def run_telegram_channel(token: str, handle: ChannelHandler) -> None:
    """Poll Telegram until the task is cancelled.

    The caller runs this as a background task and cancels it on shutdown; the
    `finally` block is what stops the updater and closes the HTTP session.
    """
    ext = load_telegram_ext()
    if ext is None:
        raise RuntimeError(INSTALL_HINT)

    application = build_application(token, handle, ext)
    await application.initialize()
    await application.start()
    await application.updater.start_polling()
    try:
        await asyncio.Event().wait()  # until the task is cancelled
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()
