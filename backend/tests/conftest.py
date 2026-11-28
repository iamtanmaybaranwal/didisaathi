import os
import sys
import tempfile
from pathlib import Path

# Isolate tests from the developer's .env and data folder before the app is imported.
_tmp = tempfile.mkdtemp(prefix="didi_test_")
os.environ["DATA_DIR"] = _tmp
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
for k in ["GEMINI_API_KEY", "SARVAM_API_KEY", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET",
          "RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET", "DEMO_LEADER_PHONE", "DEMO_BUYER_PHONE",
          "DEMO_MEMBER_PHONE"]:
    os.environ[k] = ""
os.environ["WHATSAPP_VERIFY_TOKEN"] = "didisaathi"
os.environ["PUBLIC_BASE_URL"] = "http://localhost:8000"
os.environ["AUTOPILOT"] = "true"
os.environ["LLM_DISABLED"] = "true"
os.environ["DEMO_MODE"] = "true"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
