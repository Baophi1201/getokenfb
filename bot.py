# ============================================================
#  Facebook Cookie Refresh Bot - Telegram
# ============================================================

import re
import os
import sys
import random
import string
import json
import time
import subprocess
import requests
import uuid
import base64
import io
import struct

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Random import get_random_bytes

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

TOKEN       = os.environ.get("BOT_TOKEN", "")
ADMIN_ID    = int(os.environ.get("ADMIN_ID", "0"))
GITHUB_REPO = "https://github.com/Baophi1201/getokenfb.git"
BOT_SCRIPT  = os.path.abspath(__file__)

# ============================================================
#  STATES
# ============================================================
WAIT_COOKIE, WAIT_UID, WAIT_PASS = range(3)


# ============================================================
#  MÃ HÓA MẬT KHẨU FACEBOOK
# ============================================================

class FacebookPasswordEncryptor:
    @staticmethod
    def get_public_key():
        try:
            url = "https://b-graph.facebook.com/pwd_key_fetch"
            params = {
                "version": "2",
                "flow": "CONTROLLER_INITIALIZATION",
                "method": "GET",
                "fb_api_req_friendly_name": "pwdKeyFetch",
                "fb_api_caller_class": "com.facebook.auth.login.AuthOperations",
                "access_token": "438142079694454|fc0a7caa49b192f64f6f5a6d9643bb28",
            }
            response = requests.post(url, params=params).json()
            return response.get("public_key"), str(response.get("key_id", "25"))
        except Exception as e:
            raise Exception(f"Không thể lấy public key: {e}")

    @staticmethod
    def encrypt(password, public_key=None, key_id="25"):
        if public_key is None:
            public_key, key_id = FacebookPasswordEncryptor.get_public_key()
        try:
            rand_key = get_random_bytes(32)
            iv = get_random_bytes(12)
            pubkey = RSA.import_key(public_key)
            cipher_rsa = PKCS1_v1_5.new(pubkey)
            encrypted_rand_key = cipher_rsa.encrypt(rand_key)
            cipher_aes = AES.new(rand_key, AES.MODE_GCM, nonce=iv)
            current_time = int(time.time())
            cipher_aes.update(str(current_time).encode("utf-8"))
            encrypted_passwd, auth_tag = cipher_aes.encrypt_and_digest(password.encode("utf-8"))
            buf = io.BytesIO()
            buf.write(bytes([1, int(key_id)]))
            buf.write(iv)
            buf.write(struct.pack("<h", len(encrypted_rand_key)))
            buf.write(encrypted_rand_key)
            buf.write(auth_tag)
            buf.write(encrypted_passwd)
            encoded = base64.b64encode(buf.getvalue()).decode("utf-8")
            return f"#PWD_FB4A:2:{current_time}:{encoded}"
        except Exception as e:
            raise Exception(f"Lỗi khi mã hóa mật khẩu: {e}")


# ============================================================
#  APP TOKENS
# ============================================================

class FacebookAppTokens:
    @staticmethod
    def extract_token_prefix(token: str) -> str:
        for i, char in enumerate(token):
            if char.islower():
                return token[:i]
        return token


# ============================================================
#  LOGIN FACEBOOK
# ============================================================

class FacebookLogin:
    API_URL      = "https://b-graph.facebook.com/auth/login"
    ACCESS_TOKEN = "350685531728|62f8ce9f74b12f84c123cc23437a4a32"
    API_KEY      = "882a8490361da98702bf97a021ddc14d"
    SIG          = "214049b9f17c38bd767de53752b53946"

    BASE_HEADERS = {
        "content-type": "application/x-www-form-urlencoded",
        "x-fb-net-hni": "45201",
        "zero-rated": "0",
        "x-fb-sim-hni": "45201",
        "x-fb-connection-quality": "EXCELLENT",
        "x-fb-friendly-name": "authenticate",
        "x-fb-connection-bandwidth": "78032897",
        "x-tigon-is-retry": "False",
        "authorization": "OAuth null",
        "x-fb-connection-type": "WIFI",
        "x-fb-device-group": "3342",
        "priority": "u=3,i",
        "x-fb-http-engine": "Liger",
        "x-fb-client-ip": "True",
        "x-fb-server-cluster": "True",
    }

    def __init__(self, uid_phone_mail: str, password: str, machine_id: str = None):
        self.uid_phone_mail = uid_phone_mail
        self.password = (
            password if password.startswith("#PWD_FB4A")
            else FacebookPasswordEncryptor.encrypt(password)
        )
        self.session              = requests.Session()
        self.device_id            = str(uuid.uuid4())
        self.adid                 = str(uuid.uuid4())
        self.secure_family_device_id = str(uuid.uuid4())
        self.machine_id           = machine_id or self._generate_machine_id()
        self.jazoest              = "".join(random.choices(string.digits, k=5))
        self.sim_serial           = "".join(random.choices(string.digits, k=20))
        self.headers              = self._build_headers()
        self.data                 = self._build_data()

    @staticmethod
    def _generate_machine_id() -> str:
        return "".join(random.choices(string.ascii_letters + string.digits, k=24))

    def _build_headers(self) -> dict:
        h = self.BASE_HEADERS.copy()
        h.update({
            "x-fb-request-analytics-tags": (
                '{"network_tags":{"product":"350685531728","retry_attempt":"0"},'
                '"application_tags":"unknown"}'
            ),
            "user-agent": (
                "Dalvik/2.1.0 (Linux; U; Android 9; 23113RKC6C Build/PQ3A.190705.08211809) "
                "[FBAN/FB4A;FBAV/417.0.0.33.65;FBPN/com.facebook.katana;FBLC/vi_VN;"
                "FBBV/480086274;FBCR/MobiFone;FBMF/Redmi;FBBD/Redmi;FBDV/23113RKC6C;"
                "FBSV/9;FBCA/x86:armeabi-v7a;FBDM/{density=1.5,width=1280,height=720};"
                "FB_FW/1;FBRV/0;]"
            ),
        })
        return h

    def _build_data(self) -> dict:
        return {
            "format": "json",
            "email": self.uid_phone_mail,
            "password": self.password,
            "credentials_type": "password",
            "generate_session_cookies": "1",
            "locale": "vi_VN",
            "client_country_code": "VN",
            "api_key": self.API_KEY,
            "access_token": self.ACCESS_TOKEN,
            "adid": self.adid,
            "device_id": self.device_id,
            "generate_analytics_claim": "1",
            "community_id": "",
            "linked_guest_account_userid": "",
            "cpl": "true",
            "try_num": "1",
            "family_device_id": self.device_id,
            "secure_family_device_id": self.secure_family_device_id,
            "sim_serials": f'["{self.sim_serial}"]',
            "openid_flow": "android_login",
            "openid_provider": "google",
            "openid_tokens": "[]",
            "account_switcher_uids": f'["{self.uid_phone_mail}"]',
            "fb4a_shared_phone_cpl_experiment": "fb4a_shared_phone_nonce_cpl_at_risk_v3",
            "fb4a_shared_phone_cpl_group": "enable_v3_at_risk",
            "enroll_misauth": "false",
            "error_detail_type": "button_with_disabled",
            "source": "login",
            "machine_id": self.machine_id,
            "jazoest": self.jazoest,
            "meta_inf_fbmeta": "V2_UNTAGGED",
            "advertiser_id": self.adid,
            "encrypted_msisdn": "",
            "currently_logged_in_userid": "0",
            "fb_api_req_friendly_name": "authenticate",
            "fb_api_caller_class": "Fb4aAuthHandler",
            "sig": self.SIG,
        }

    def login(self) -> dict:
        try:
            resp = self.session.post(self.API_URL, headers=self.headers, data=self.data)
            rj   = resp.json()

            if "access_token" in rj:
                cookie_string = ""
                if "session_cookies" in rj:
                    cookie_string = "; ".join(
                        f"{c['name']}={c['value']}" for c in rj["session_cookies"]
                    )
                return {
                    "success": True,
                    "access_token": rj["access_token"],
                    "cookie_string": cookie_string,
                }

            if "error" in rj:
                return {
                    "success": False,
                    "error": rj["error"].get("error_user_msg")
                             or rj["error"].get("message", "Unknown error"),
                }

            return {"success": False, "error": "Unknown response format"}

        except Exception as e:
            return {"success": False, "error": str(e)}


# ============================================================
#  HÀM TIỆN ÍCH
# ============================================================

def extract_cookie_val(cookie: str, key: str):
    if not cookie:
        return None
    m = re.search(f"{key}=([^;]+)", cookie)
    return m.group(1) if m else None


def get_token_from_cookie(cookie: str):
    """Thử lấy token trực tiếp từ cookie (tránh checkpoint)."""
    headers = {
        "cookie": cookie,
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
    }
    try:
        r = requests.get("https://business.facebook.com/business_locations",
                         headers=headers, timeout=10)
        t = re.search(r"(EAAG\w+)", r.text)
        if t:
            return t.group(1)
        r = requests.get("https://adsmanager.facebook.com/adsmanager/manage/campaigns",
                         headers=headers, timeout=10)
        t = re.search(r"(EAA\w+)", r.text)
        if t:
            return t.group(1)
    except Exception:
        pass
    return None


# ============================================================
#  TELEGRAM HANDLERS
# ============================================================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "👋 <b>Xin chào!</b>\n\n"
        "Gõ /gettoken để bắt đầu lấy cookie Facebook.\n"
        "Gõ /cancel để huỷ bất kỳ lúc nào.",
        parse_mode="HTML",
    )


async def cmd_gettoken(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "📋 <b>Bước 1/2</b> — Gửi Cookie Facebook của bạn:\n"
        "<i>(Ví dụ: c_user=123456; xs=abc; datr=xyz...)</i>",
        parse_mode="HTML",
    )
    return WAIT_COOKIE


async def wait_cookie(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cookie = update.message.text.strip()
    context.user_data["cookie"] = cookie
    uid = extract_cookie_val(cookie, "c_user")
    context.user_data["uid"] = uid or ""

    if uid:
        await update.message.reply_text(
            f"✅ Tìm thấy UID: <code>{uid}</code>\n\n"
            "📋 <b>Bước 2/2</b> — Nhập mật khẩu Facebook:",
            parse_mode="HTML",
        )
        return WAIT_PASS
    else:
        await update.message.reply_text(
            "⚠️ Không tìm thấy UID trong cookie.\n\n"
            "Nhập UID (số) của tài khoản:",
            parse_mode="HTML",
        )
        return WAIT_UID


async def wait_uid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["uid"] = update.message.text.strip()
    await update.message.reply_text(
        "📋 <b>Bước 2/2</b> — Nhập mật khẩu Facebook:",
        parse_mode="HTML",
    )
    return WAIT_PASS


async def wait_pass(update: Update, context: ContextTypes.DEFAULT_TYPE):
    password   = update.message.text.strip()
    cookie_str = context.user_data["cookie"]
    uid        = context.user_data["uid"]

    await update.message.reply_text("⏳ Đang xử lý...")

    # Ưu tiên lấy token trực tiếp từ cookie
    token = get_token_from_cookie(cookie_str)
    if token and uid:
        await update.message.reply_text(
            "✅ <b>Lấy được token từ Cookie (an toàn)</b>\n\n"
            f"<b>UID:</b> <code>{uid}</code>\n\n"
            f"<b>Token:</b>\n<code>{token}</code>\n\n"
            f"<b>Cookie:</b>\n<code>{cookie_str}</code>",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    # Fallback: login qua API để lấy cookie mới
    datr = extract_cookie_val(cookie_str, "datr")
    try:
        fb     = FacebookLogin(uid_phone_mail=uid, password=password, machine_id=datr)
        result = fb.login()
    except Exception as e:
        await update.message.reply_text(f"❌ Lỗi hệ thống: {e}")
        return ConversationHandler.END

    if not result["success"]:
        await update.message.reply_text(
            f"❌ Đăng nhập thất bại:\n<code>{result['error']}</code>\n\n"
            "Gõ /gettoken để thử lại.",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    new_cookie = result["cookie_string"] or cookie_str
    new_uid    = extract_cookie_val(new_cookie, "c_user") or uid

    await update.message.reply_text(
        "✅ <b>Đăng nhập thành công!</b>\n\n"
        f"<b>UID:</b> <code>{new_uid}</code>\n\n"
        f"<b>Token:</b>\n<code>{result['access_token']}</code>\n\n"
        f"<b>Cookie mới:</b>\n<code>{new_cookie}</code>",
        parse_mode="HTML",
    )
    return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("❌ Đã huỷ. Gõ /gettoken để bắt đầu lại.")
    return ConversationHandler.END


async def cmd_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Pull code mới từ GitHub rồi restart bot."""
    user_id = update.effective_user.id
    if ADMIN_ID != 0 and user_id != ADMIN_ID:
        await update.message.reply_text("⛔ Bạn không có quyền dùng lệnh này.")
        return

    await update.message.reply_text("⏳ Đang pull code mới từ GitHub...")
    work_dir = os.path.dirname(BOT_SCRIPT)
    try:
        git_dir = os.path.join(work_dir, ".git")
        cmd = (
            ["git", "clone", GITHUB_REPO, "."]
            if not os.path.exists(git_dir)
            else ["git", "pull", "origin", "main"]
        )
        r = subprocess.run(cmd, cwd=work_dir, capture_output=True, text=True)
        output = r.stdout.strip() or r.stderr.strip() or "Không có output"
        await update.message.reply_text(
            f"✅ Pull xong!\n\n<code>{output}</code>\n\n⏳ Đang restart...",
            parse_mode="HTML",
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Lỗi khi pull: {e}")
        return

    subprocess.Popen([sys.executable, BOT_SCRIPT])
    os.kill(os.getpid(), 9)


# ============================================================
#  KHỞI ĐỘNG
# ============================================================

def main():
    app = Application.builder().token(TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("gettoken", cmd_gettoken)],
        states={
            WAIT_COOKIE: [MessageHandler(filters.TEXT & ~filters.COMMAND, wait_cookie)],
            WAIT_UID:    [MessageHandler(filters.TEXT & ~filters.COMMAND, wait_uid)],
            WAIT_PASS:   [MessageHandler(filters.TEXT & ~filters.COMMAND, wait_pass)],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
    )

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("update", cmd_update))
    app.add_handler(conv)

    print("Bot đang chạy...")
    app.run_polling()


if __name__ == "__main__":
    main()
