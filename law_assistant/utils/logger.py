import logging


# 全局日志打印器
def setup_logger(name: str = "leave_system") -> logging.Logger:
    # 初始化logger对象
    logger = logging.getLogger(name)
    # 设置日志级别
    logger.setLevel(logging.DEBUG)

    if not logger.handlers:
        # StreamHandler控制台日志控制器，将日志打印到控制台
        # FileHandler文件日志控制器，将日志写入文件中
        handler = logging.StreamHandler()
        # 设置日志级别
        handler.setLevel(logging.DEBUG)
        # 设置日志打印格式
        # asctime: 日志时间，
        # levelname: 日志级别，
        # name: 程序执行的文件名，
        # message: 日志内容
        # datefmt: 日志时间格式化
        formatter = logging.Formatter(
            "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger