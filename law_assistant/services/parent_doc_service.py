"""
父文档存储(Mysql)服务，提供父文档的存储和查询功能
"""
from typing import List, Optional

from langchain_core.documents import Document
from sqlalchemy.orm import Session

from database.mysql_db import LegalParentDoc
from utils.logger import setup_logger

logger = setup_logger(__name__)



# class ParentDocStore:

# 批量写入父文档（幂等：存在则更新）
@staticmethod
def save_parent_docs(db: Session, parent_docs: List[Document]) -> dict:
    """批量写入父文档（幂等：存在则更新）"""
    try:
        for idx, doc in enumerate(parent_docs):
            meta = doc.metadata.copy()
            doc_id = meta.get("doc_id")


            existing = db.query(LegalParentDoc).filter_by(id=doc_id).first()
            if existing:
                existing.content = doc.page_content
                existing.metadata_ = meta
                existing.title = meta.get("title","")
            else:
                record = LegalParentDoc(
                    id=doc_id,
                    title=meta.get("source", ""),
                    content=doc.page_content,
                    chunk_index=idx,
                    metadata_=meta,
                )
                db.add(record)# 添加记录

        db.commit()# 提交事务
        logger.info(f"父文档写入成功，共 {len(parent_docs)} 条")
        return {"status": "success", "count": len(parent_docs)}

    except Exception as e:
        db.rollback()
        logger.error(f"父文档写入失败: {e}")
        return {"status": "error", "msg": str(e)}




# 根据 doc_id 查询父文档
@staticmethod
def get_parent_doc(db: Session, doc_id: str) -> Optional[Document]:
    """根据 doc_id 回查父文档"""
    try:
        record = db.query(LegalParentDoc).filter_by(id=doc_id).first()
        if record is None:
            return None
        return Document(
            page_content=record.content,
            metadata=record.metadata_ or {},
        )

    except Exception as e:
        logger.error(f"父文档查询失败: {e}")
        return None
