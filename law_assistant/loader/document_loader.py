"""
文档加载器
"""
from langchain_community.document_loaders import UnstructuredMarkdownLoader
from langchain_mineru import MinerULoader

from utils.logger import setup_logger

# 日志
logger = setup_logger(__name__)


class DocumentLoader:
    def __init__(self,file_path):
        self.file_path = file_path

    # markdown文档加载
    def markdown_load(self):
        try:
            md_loader = UnstructuredMarkdownLoader(file_path=self.file_path)
            docs = md_loader.load()

            logger.info("加载markdown文档成功!")
            return docs
        except Exception as e:
            logger.error(f"加载markdown文档出错：{e}")
            return None



    # minerUminerU加载器：可以加载pdf、word等
    def mineru_load(self,suffix):
        try:
            mu_loader = MinerULoader(source=self.file_path)
            docs = mu_loader.load()
            logger.info(f"加载.{suffix}文档成功！")
            return docs
        except Exception as e:
            logger.error(f"加载.{suffix}文档出错：{e}")
            return None

    # 定义通用加载器
    def load(self):
        # 获取文件名后缀
        suffix = self.file_path.split(".")[-1]
        if suffix == "md":
            return self.markdown_load()
        elif suffix in ["pdf", "doc", "docx"]:
            return self.mineru_load(suffix)
        else:
            logger.error("不支持该文件格式")
            raise Exception("不支持该文件格式")



