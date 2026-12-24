"""
邮箱服务类配置
功能：
1.生成随机验证码
2.将验证码发送到收件人邮箱中
"""
import random
import smtplib
from email.mime.text import MIMEText

from utils.config import smtp_host, smtp_port, smtp_user, smtp_password
from utils.logger import setup_logger

logger = setup_logger(__name__)


class EmailService:
    def __init__(self):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password

    # 生成随机验证码
    def generate_vcode(self):
        vcode = "".join(random.choices("0123456789", k=6))
        return vcode

    def send_vcode(self, to_email: str, vcode: str):
        try:
            # 邮件正文
            content = f"您好！您的邮箱验证码为：{vcode}"

            # 创建邮件消息对象
            msg = MIMEText(content, "plain", "utf-8")
            # 邮件标题
            msg["Subject"] = "邮箱验证码"
            msg["From"] = self.smtp_user
            msg["To"] = to_email

            # 发邮件
            # 通过host和port连接qq邮箱服务器
            # 通过user和password登录到qq邮箱服务器
            # 发送邮件
            with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port) as server:
                server.login(self.smtp_user, self.smtp_password)
                server.sendmail(self.smtp_user, [to_email], msg.as_string())

            return True
        except Exception as e:
            logger.error("发送邮件失败", e)
            return False