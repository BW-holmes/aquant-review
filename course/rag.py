"""从 vue-fast-pro 的 rag_backend/main.py 拆出的文档分块及余弦检索。"""
import io

import numpy as np
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150


def load_document(content, suffix, first_page=1, last_page=None):
    if suffix == ".txt":
        docs = [Document(page_content=content.decode("utf-8-sig"), metadata={"page": 1})]
    else:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise ValueError("请上传可直接读取的 PDF。")
        end = len(reader.pages) if last_page is None else last_page
        if not 1 <= first_page <= end <= len(reader.pages):
            raise ValueError(f"该 PDF 共 {len(reader.pages)} 页，请检查起止页。")
        docs = [Document(page_content=reader.pages[i - 1].extract_text() or "", metadata={"page": i})
                for i in range(first_page, end + 1)]
    return docs


def split_with_line_priority(docs):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP, separators=["\n\n", "\n", "。", "，", " ", ""])
    # 每页独立切块，将短行保留在同一上下文中，表格数值可与列名一同检索。
    return splitter.split_documents(docs)


def vec2str(vec):
    return ",".join(str(float(x)) for x in vec)


def str2vec(value):
    return np.fromstring(value, dtype=np.float32, sep=",")


def search_topk(query_vec, rows, top_k=3):
    if not rows:
        return []
    vectors = np.stack([str2vec(r["embedding_str"]) for r in rows])
    q_norm = query_vec / np.linalg.norm(query_vec)
    mat_norm = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    scores = mat_norm @ q_norm.T
    result = []
    for i in np.argsort(-scores, kind="stable")[:top_k]:
        item = {k: v for k, v in dict(rows[int(i)]).items() if k != "embedding_str"}
        item["similarity_score"] = round(float(scores[i]), 5)
        result.append(item)
    return result
