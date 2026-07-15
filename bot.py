# ============================================================
#  Facebook Page Transfer Bot - Telegram
#  Gộp từ LayToken.py + main.py
# ============================================================

import re
import os
import sys
import random
import string
import json
import time
import subprocess
import traceback
import requests
import uuid
import pyotp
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

TOKEN = "8920316117:AAHM-nV7uAvC-9dMCQgErm9iSBE5zihPQuw"
ADMIN_ID = 0        # <-- Thay bằng Telegram user ID của bạn (để bảo vệ lệnh /update)
GITHUB_REPO = "https://github.com/Baophi1201/getokenfb.git"
BOT_SCRIPT = os.path.abspath(__file__)  # Đường dẫn file bot hiện tại

# ============================================================
#  STATES cho ConversationHandler
# ============================================================
(
    SRC_COOKIE,
    SRC_UID,
    SRC_PASS,
    DST_COOKIE,
    DST_UID,
    DST_PASS,
    CONFIRM_TRANSFER,
) = range(7)

# ============================================================
#  LỚP MÃ HÓA MẬT KHẨU FACEBOOK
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
    APPS = {
        "FB_ANDROID": {"name": "Facebook For Android", "app_id": "350685531728"},
        "MESSENGER_ANDROID": {"name": "Facebook Messenger For Android", "app_id": "256002347743983"},
        "FB_LITE": {"name": "Facebook For Lite", "app_id": "275254692598279"},
        "MESSENGER_LITE": {"name": "Facebook Messenger For Lite", "app_id": "200424423651082"},
        "ADS_MANAGER_ANDROID": {"name": "Ads Manager App For Android", "app_id": "438142079694454"},
        "PAGES_MANAGER_ANDROID": {"name": "Pages Manager For Android", "app_id": "121876164619130"},
    }

    @staticmethod
    def get_app_id(app_key):
        app = FacebookAppTokens.APPS.get(app_key)
        return app["app_id"] if app else None

    @staticmethod
    def get_all_app_keys():
        return list(FacebookAppTokens.APPS.keys())

    @staticmethod
    def extract_token_prefix(token):
        for i, char in enumerate(token):
            if char.islower():
                return token[:i]
        return token


# ============================================================
#  LOGIN FACEBOOK
# ============================================================

class FacebookLogin:
    API_URL = "https://b-graph.facebook.com/auth/login"
    ACCESS_TOKEN = "350685531728|62f8ce9f74b12f84c123cc23437a4a32"
    API_KEY = "882a8490361da98702bf97a021ddc14d"
    SIG = "214049b9f17c38bd767de53752b53946"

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

    def __init__(self, uid_phone_mail, password, machine_id=None):
        self.uid_phone_mail = uid_phone_mail
        self.password = (
            password if password.startswith("#PWD_FB4A")
            else FacebookPasswordEncryptor.encrypt(password)
        )
        self.twwwoo2fa = ""  # Không dùng 2FA
        self.convert_token_to = []
        self.session = requests.Session()
        self.device_id = str(uuid.uuid4())
        self.adid = str(uuid.uuid4())
        self.secure_family_device_id = str(uuid.uuid4())
        self.machine_id = machine_id if machine_id else self._generate_machine_id()
        self.jazoest = "".join(random.choices(string.digits, k=5))
        self.sim_serial = "".join(random.choices(string.digits, k=20))
        self.headers = self._build_headers()
        self.data = self._build_data()

    @staticmethod
    def _generate_machine_id():
        return "".join(random.choices(string.ascii_letters + string.digits, k=24))

    def _build_headers(self):
        h = self.BASE_HEADERS.copy()
        h.update({
            "x-fb-request-analytics-tags": '{"network_tags":{"product":"350685531728","retry_attempt":"0"},"application_tags":"unknown"}',
            "user-agent": (
                "Dalvik/2.1.0 (Linux; U; Android 9; 23113RKC6C Build/PQ3A.190705.08211809) "
                "[FBAN/FB4A;FBAV/417.0.0.33.65;FBPN/com.facebook.katana;FBLC/vi_VN;"
                "FBBV/480086274;FBCR/MobiFone;FBMF/Redmi;FBBD/Redmi;FBDV/23113RKC6C;"
                "FBSV/9;FBCA/x86:armeabi-v7a;FBDM/{density=1.5,width=1280,height=720};"
                "FB_FW/1;FBRV/0;]"
            ),
        })
        return h

    def _build_data(self):
        d = {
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
        return d

    def _parse_success_response(self, response_json):
        original_token = response_json.get("access_token")
        original_prefix = FacebookAppTokens.extract_token_prefix(original_token)
        result = {
            "success": True,
            "original_token": {
                "token_prefix": original_prefix,
                "access_token": original_token,
            },
            "cookies": {},
        }
        if "session_cookies" in response_json:
            cookies_dict = {}
            cookies_string = ""
            for cookie in response_json["session_cookies"]:
                cookies_dict[cookie["name"]] = cookie["value"]
                cookies_string += f"{cookie['name']}={cookie['value']}; "
            result["cookies"] = {
                "dict": cookies_dict,
                "string": cookies_string.rstrip("; "),
            }
        return result

    def login(self):
        try:
            response = self.session.post(self.API_URL, headers=self.headers, data=self.data)
            response_json = response.json()
            if "access_token" in response_json:
                return self._parse_success_response(response_json)
            if "error" in response_json:
                return {
                    "success": False,
                    "error": response_json["error"].get("message", "Unknown error"),
                    "error_user_msg": response_json["error"].get("error_user_msg"),
                }
            return {"success": False, "error": "Unknown response format"}
        except json.JSONDecodeError:
            return {"success": False, "error": "Response không phải JSON hợp lệ"}
        except Exception as e:
            return {"success": False, "error": str(e)}


# ============================================================
#  HÀM TIỆN ÍCH
# ============================================================

def extract_cookie_val(cookie: str, key: str):
    if not cookie:
        return None
    match = re.search(f"{key}=([^;]+)", cookie)
    return match.group(1) if match else None


def get_token_from_cookie_directly(cookie: str):
    """Thử lấy token trực tiếp từ cookie (tránh checkpoint)."""
    headers = {
        "cookie": cookie,
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
    }
    try:
        res = requests.get("https://business.facebook.com/business_locations", headers=headers, timeout=10)
        token = re.search(r"(EAAG\w+)", res.text)
        if token:
            return token.group(1)
        res = requests.get(
            "https://adsmanager.facebook.com/adsmanager/manage/campaigns",
            headers=headers, timeout=10,
        )
        token = re.search(r"(EAA\w+)", res.text)
        if token:
            return token.group(1)
    except Exception:
        pass
    return None


def do_facebook_login(cookie_str: str, uid: str, password: str):
    """Đăng nhập Facebook, trả về dict {success, token, uid, cookie_string}."""
    # Ưu tiên lấy token từ cookie
    token = get_token_from_cookie_directly(cookie_str)
    if not uid:
        uid = extract_cookie_val(cookie_str, "c_user") or ""
    if token and uid:
        return {"success": True, "token": token, "uid": uid, "cookie_string": cookie_str}

    # Fallback: login qua API
    datr = extract_cookie_val(cookie_str, "datr")
    try:
        fb = FacebookLogin(uid_phone_mail=uid, password=password, machine_id=datr)
        result = fb.login()
        if result.get("success"):
            cookie_string = result.get("cookies", {}).get("string", cookie_str)
            actual_uid = extract_cookie_val(cookie_string, "c_user") or uid
            return {
                "success": True,
                "token": result["original_token"]["access_token"],
                "uid": actual_uid,
                "cookie_string": cookie_string,
            }
        return {"success": False, "error": result.get("error", "Unknown error")}
    except Exception as e:
        return {"success": False, "error": str(e)}


def add_admin(page_id: str, page_token: str, user_token: str, target_uid: str):
    """Mời Admin (Classic + NPE)."""
    try:
        res = requests.post(
            f"https://graph.facebook.com/v19.0/{page_id}/roles",
            data={"user": target_uid, "role": "ADMIN", "access_token": page_token},
        ).json()
        if res.get("success"):
            return True, "Success (Classic)"
    except Exception:
        pass
    try:
        res = requests.post(
            f"https://graph.facebook.com/v19.0/{page_id}/page_access_invites",
            data={
                "invitee": target_uid,
                "business_user_assets_access_set": "FULL_CONTROL",
                "receiver_type": "USER",
                "access_token": user_token,
            },
        ).json()
        if res.get("success") or "id" in res:
            return True, "Success (NPE)"
    except Exception:
        pass
    return False, "Thất bại (Page hoặc Token lỗi)"


def accept_all_invites(target_token: str) -> int:
    count = 0
    try:
        res_inv = requests.get(
            f"https://graph.facebook.com/v19.0/me/page_access_invites?access_token={target_token}"
        ).json()
        for invite in res_inv.get("data", []):
            invite_id = invite.get("id")
            res = requests.post(
                f"https://graph.facebook.com/v19.0/{invite_id}",
                data={"status": "ACCEPTED", "access_token": target_token},
            ).json()
            if res.get("success"):
                count += 1
            time.sleep(1)
    except Exception:
        pass
    return count


# ============================================================
#  TELEGRAM BOT HANDLERS
# ============================================================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "👋 <b>Chào mừng bạn!</b>\n\n"
        "Bot hỗ trợ <b>chuyển Page Facebook</b> từ nick gốc sang nick nhận.\n\n"
        "Gõ /transfer để bắt đầu.\n"
        "Gõ /cancel để huỷ bất kỳ lúc nào.",
        parse_mode="HTML",
    )


async def cmd_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "📋 <b>Bước 1/6 — Nick GỐC</b>\n\n"
        "Gửi Cookie của nick gốc:\n"
        "<i>(Ví dụ: c_user=123; xs=abc; datr=xyz)</i>",
        parse_mode="HTML",
    )
    return SRC_COOKIE


async def src_cookie(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cookie = update.message.text.strip()
    context.user_data["src_cookie"] = cookie
    uid = extract_cookie_val(cookie, "c_user")
    context.user_data["src_uid"] = uid or ""

    if uid:
        await update.message.reply_text(
            f"✅ Tìm thấy UID: <code>{uid}</code>\n\n"
            "📋 <b>Bước 2/6</b> — Nhập mật khẩu nick gốc:",
            parse_mode="HTML",
        )
        return SRC_PASS
    else:
        await update.message.reply_text(
            "⚠️ Không tìm thấy UID trong cookie.\n\n"
            "📋 <b>Bước 2/6</b> — Nhập UID nick gốc:",
            parse_mode="HTML",
        )
        return SRC_UID


async def src_uid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["src_uid"] = update.message.text.strip()
    await update.message.reply_text(
        "📋 <b>Bước 3/6</b> — Nhập mật khẩu nick gốc:",
        parse_mode="HTML",
    )
    return SRC_PASS


async def src_pass(update: Update, context: ContextTypes.DEFAULT_TYPE):
    password = update.message.text.strip()
    await update.message.reply_text("⏳ Đang đăng nhập nick gốc...")

    result = do_facebook_login(
        context.user_data["src_cookie"],
        context.user_data["src_uid"],
        password,
    )

    if not result["success"]:
        await update.message.reply_text(
            f"❌ Đăng nhập thất bại: {result.get('error')}\n\n"
            "Gõ /transfer để thử lại."
        )
        return ConversationHandler.END

    context.user_data["src_token"] = result["token"]
    context.user_data["src_uid"] = result["uid"]
    await update.message.reply_text(
        f"✅ Đăng nhập nick gốc thành công! UID: <code>{result['uid']}</code>\n\n"
        "📋 <b>Bước 4/6 — Nick NHẬN</b>\n\n"
        "Gửi Cookie của nick nhận:",
        parse_mode="HTML",
    )
    return DST_COOKIE


async def dst_cookie(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cookie = update.message.text.strip()
    context.user_data["dst_cookie"] = cookie
    uid = extract_cookie_val(cookie, "c_user")
    context.user_data["dst_uid"] = uid or ""

    if uid:
        await update.message.reply_text(
            f"✅ Tìm thấy UID: <code>{uid}</code>\n\n"
            "📋 <b>Bước 5/6</b> — Nhập mật khẩu nick nhận:",
            parse_mode="HTML",
        )
        return DST_PASS
    else:
        await update.message.reply_text(
            "⚠️ Không tìm thấy UID trong cookie.\n\n"
            "📋 <b>Bước 5/6</b> — Nhập UID nick nhận:",
            parse_mode="HTML",
        )
        return DST_UID


async def dst_uid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["dst_uid"] = update.message.text.strip()
    await update.message.reply_text(
        "📋 <b>Bước 6/6</b> — Nhập mật khẩu nick nhận:",
        parse_mode="HTML",
    )
    return DST_PASS


async def dst_pass(update: Update, context: ContextTypes.DEFAULT_TYPE):
    password = update.message.text.strip()
    await update.message.reply_text("⏳ Đang đăng nhập nick nhận...")

    result = do_facebook_login(
        context.user_data["dst_cookie"],
        context.user_data["dst_uid"],
        password,
    )

    if not result["success"]:
        await update.message.reply_text(
            f"❌ Đăng nhập thất bại: {result.get('error')}\n\n"
            "Gõ /transfer để thử lại."
        )
        return ConversationHandler.END

    context.user_data["dst_token"] = result["token"]
    context.user_data["dst_uid"] = result["uid"]

    await update.message.reply_text(
        f"✅ Đăng nhập nick nhận thành công! UID: <code>{result['uid']}</code>\n\n"
        "📋 <b>Nhập Page ID</b> cần chuyển.\n"
        "Nhiều page cách nhau dấu phẩy, ví dụ: <code>123456789,987654321</code>\n"
        "Hoặc gõ <code>all</code> để chuyển toàn bộ page của nick gốc.",
        parse_mode="HTML",
    )
    return CONFIRM_TRANSFER


async def confirm_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    raw = update.message.text.strip()
    src_token = context.user_data["src_token"]
    dst_token = context.user_data["dst_token"]
    dst_uid = context.user_data["dst_uid"]

    # Xây danh sách pages để xử lý
    if raw.lower() == "all":
        # Lấy tất cả page của nick gốc
        await update.message.reply_text("⏳ Đang lấy danh sách page của nick gốc...")
        try:
            res = requests.get(
                f"https://graph.facebook.com/v19.0/me/accounts"
                f"?access_token={src_token}&limit=100"
            ).json()
            pages = res.get("data", [])
        except Exception:
            pages = []

        if not pages:
            await update.message.reply_text(
                "❌ Không tìm thấy page nào trên nick gốc.\nGõ /transfer để thử lại."
            )
            return ConversationHandler.END
    else:
        # Người dùng nhập page ID thủ công
        page_ids = [p.strip() for p in raw.split(",") if p.strip()]
        if not page_ids:
            await update.message.reply_text("⚠️ Không có Page ID hợp lệ. Thử lại:")
            return CONFIRM_TRANSFER
        pages = [{"id": pid, "name": pid, "access_token": src_token} for pid in page_ids]

    await update.message.reply_text(
        f"⏳ Đang chuyển {len(pages)} page cho UID <code>{dst_uid}</code>...",
        parse_mode="HTML",
    )

    lines = []
    for p in pages:
        p_id = p.get("id")
        p_name = p.get("name", p_id)
        p_token = p.get("access_token", src_token)
        success, msg = add_admin(p_id, p_token, src_token, dst_uid)
        icon = "✅" if success else "❌"
        lines.append(f"{icon} {p_name} — {msg}")
        time.sleep(2)

    result_text = "\n".join(lines)
    await update.message.reply_text(
        f"📊 <b>Kết quả mời admin:</b>\n{result_text}",
        parse_mode="HTML",
    )

    # Tự động chấp nhận lời mời trên nick nhận
    await update.message.reply_text("⏳ Đang tự động chấp nhận lời mời trên nick nhận...")
    time.sleep(3)
    accepted = accept_all_invites(dst_token)
    await update.message.reply_text(
        f"🎉 <b>Hoàn tất!</b> Đã chấp nhận <b>{accepted}</b> lời mời.\n\nGõ /transfer để chuyển tiếp.",
        parse_mode="HTML",
    )
    return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("❌ Đã huỷ. Gõ /transfer để bắt đầu lại.")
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
        # Nếu chưa có .git thì clone, nếu có rồi thì pull
        git_dir = os.path.join(work_dir, ".git")
        if not os.path.exists(git_dir):
            result = subprocess.run(
                ["git", "clone", GITHUB_REPO, "."],
                cwd=work_dir, capture_output=True, text=True
            )
        else:
            result = subprocess.run(
                ["git", "pull", "origin", "main"],
                cwd=work_dir, capture_output=True, text=True
            )

        output = result.stdout.strip() or result.stderr.strip() or "Không có output"
        await update.message.reply_text(
            f"✅ Pull xong!\n\n<code>{output}</code>\n\n⏳ Đang restart bot...",
            parse_mode="HTML",
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Lỗi khi pull: {e}")
        return

    # Restart: spawn process mới rồi thoát process hiện tại
    subprocess.Popen([sys.executable, BOT_SCRIPT])
    os.kill(os.getpid(), 9)


# ============================================================
#  KHỞI ĐỘNG BOT
# ============================================================

def main():
    app = Application.builder().token(TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("transfer", cmd_transfer)],
        states={
            SRC_COOKIE:        [MessageHandler(filters.TEXT & ~filters.COMMAND, src_cookie)],
            SRC_UID:           [MessageHandler(filters.TEXT & ~filters.COMMAND, src_uid)],
            SRC_PASS:          [MessageHandler(filters.TEXT & ~filters.COMMAND, src_pass)],
            DST_COOKIE:        [MessageHandler(filters.TEXT & ~filters.COMMAND, dst_cookie)],
            DST_UID:           [MessageHandler(filters.TEXT & ~filters.COMMAND, dst_uid)],
            DST_PASS:          [MessageHandler(filters.TEXT & ~filters.COMMAND, dst_pass)],
            CONFIRM_TRANSFER:  [MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_transfer)],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("update", cmd_update))
    app.add_handler(conv)

    print("Bot đang chạy...")
    app.run_polling()


if __name__ == "__main__":
    main()
