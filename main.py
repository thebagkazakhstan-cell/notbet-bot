import os
import time
import hashlib
import requests
import logging
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types

# ---------------------- Логирование ----------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("bot.log", encoding="utf-8"), logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ---------------------- Конфиг ---------------------------
load_dotenv()
BOT_TOKEN   = os.getenv("TG_BOT_TOKEN")
CHANNEL_ID  = os.getenv("TG_CHANNEL_ID")   # лучше числовой -100...
FB_PIXEL_ID = os.getenv("FB_PIXEL_ID")
FB_TOKEN    = os.getenv("FB_TOKEN")
FB_GRAPH    = f"https://graph.facebook.com/v20.0/{FB_PIXEL_ID}/events"

bot = Bot(BOT_TOKEN)
dp  = Dispatcher()

# ---------------------- Хелперы --------------------------
def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def send_meta_event(ext_id: str, adset_label: str | None):
    """Отправка события в Meta CAPI"""
    payload = {
        "data": [{
            "event_name": "tg_channel_subscribe",
            "event_time": int(time.time()),
            "action_source": "chat",
            "event_source_url": f"https://t.me/{str(CHANNEL_ID).lstrip('@')}",
            "event_id": f"tgjr_{ext_id}_{int(time.time())}",
            "user_data": {"external_id": sha256(ext_id)},
            "custom_data": {"adset": adset_label}
        }]
    }
    try:
        r = requests.post(
            FB_GRAPH,
            params={"access_token": FB_TOKEN},
            json=payload,
            timeout=10
        )
        r.raise_for_status()
        logger.info(f"[CAPI] OK user_id={ext_id} adset={adset_label} resp={r.json()}")
    except Exception as e:
        logger.error(f"[CAPI] FAIL user_id={ext_id} adset={adset_label} err={e}")

# ---------------------- Хэндлер join-request -------------------------
@dp.chat_join_request()
async def on_join_request(upd: types.ChatJoinRequest):
    user = upd.from_user
    adset_label = (upd.invite_link.name if upd.invite_link else "") or None
    logger.info(
        f"[JOIN-REQUEST] chat_id={upd.chat.id} user_id={user.id} "
        f"username={user.username} adset={adset_label} "
        f"invite={getattr(upd.invite_link, 'invite_link', None)}"
    )

    send_meta_event(str(user.id), adset_label)

    try:
        await bot.approve_chat_join_request(chat_id=upd.chat.id, user_id=user.id)
        logger.info(f"[APPROVE] OK user_id={user.id} adset={adset_label}")
    except Exception as e:
        logger.error(f"[APPROVE] FAIL user_id={user.id} adset={adset_label} err={e}")

# ---------------------- Автопроверка ---------------------
async def self_check():
    me = await bot.get_me()
    logger.info(f"Bot: @{me.username} id={me.id}, CHANNEL_ID={CHANNEL_ID}")
    try:
        admins = await bot.get_chat_administrators(CHANNEL_ID)
        bot_admin = [a for a in admins if a.user.id == me.id]
        if bot_admin:
            logger.info(f"Admin OK: bot is {bot_admin[0].status} in channel")
        else:
            logger.error("Admin FAIL: bot is NOT admin in this channel")
    except Exception as e:
        logger.error(f"Cannot read channel admins. CHANNEL_ID wrong? err={e}")

# ---------------------- Запуск ---------------------------
if __name__ == "__main__":
    import asyncio
    async def main():
        logger.info("Bot started. Waiting for join requests...")
        await self_check()
        # ВАЖНО: разрешаем chat_join_request
        allowed = dp.resolve_used_update_types()
        if "chat_join_request" not in allowed:
            allowed.append("chat_join_request")
        await dp.start_polling(bot, allowed_updates=allowed)
    asyncio.run(main())
