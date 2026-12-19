"""Settings for the SparkLog Fix workflow."""

from env._base import BaseEnv


class Env(BaseEnv):
    sparklog_fix_model: str = "mistral-large-latest"
    sparklog_fix_report_dir: str = "reports"
    sparklog_fix_email_webhook_url: str | None = None
    sparklog_fix_sms_webhook_url: str | None = None
    sparklog_fix_email_from: str | None = None
    sparklog_fix_email_to: str = ""
    sparklog_fix_sms_to: str = ""


env = Env()
