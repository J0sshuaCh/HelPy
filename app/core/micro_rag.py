"""
Micro-RAG Engine para HelPy.
Indexación local ultraligera basada en SQLite FTS5 (BM25) para documentos extensos,
presentaciones, guías de clase y notas (.pdf, .md, .txt).
No requiere dependencias pesadas de embeddings externas ni GPU.
"""

import os
import re
import sqlite3
import unicodedata
from typing import List, Dict, Any, Optional
from pathlib import Path
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Palabras vacías en español e inglés más comunes para omitir en filtros de búsqueda
STOP_WORDS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "a", "al",
    "en", "con", "por", "para", "sobre", "entre", "sin", "tras", "hacia", "desde",
    "y", "e", "o", "u", "pero", "aunque", "que", "como", "cuando", "donde", "quien",
    "cual", "cuales", "por que", "porque", "es", "son", "fue", "eran", "ser", "estar",
    "tiene", "tienen", "habia", "hubo", "hay", "se", "su", "sus", "mi", "mis", "tu",
    "the", "a", "an", "and", "or", "in", "on", "at", "to", "for", "with", "by", "of"
}


def _normalizar_texto(texto: str) -> str:
    """Elimina acentos y normaliza a minúsculas para búsquedas robustas."""
    if not texto:
        return ""
    texto = unicodedata.normalize('NFD', texto)
    return ''.join(c for c in texto if unicodedata.category(c) != 'Mn').lower()


def sanitizar_consulta_fts5(consulta: str) -> str:
    """
    Convierte una consulta o pregunta en lenguaje natural en una cláusula
    válida y segura para MATCH en SQLite FTS5 usando operador OR.
    """
    limpio = _normalizar_texto(consulta)
    # Extraer palabras alfanuméricas
    tokens = re.findall(r'[\w]+', limpio, re.UNICODE)
    
    # Filtrar tokens muy cortos o stop words
    utiles = [t for t in tokens if len(t) >= 2 and t not in STOP_WORDS]
    if not utiles:
        # Fallback a tokens de longitud >= 2 si todos eran stop words
        utiles = [t for t in tokens if len(t) >= 2]
    
    if not utiles:
        return ""

    # Escapar cada token y combinar con OR para recuperar documentos relevantes
    escapados = [f'"{t}"' for t in utiles]
    return " OR ".join(escapados)


class MicroRAG:
    """
    Motor Micro-RAG en memoria SQLite para indexar y consultar chunks de texto
    con metadatos (página/sección/diapositiva).
    """

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 80):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._doc_path: str = ""
        self._total_chunks: int = 0
        self._total_chars: int = 0
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _init_db(self):
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(
                content,
                normalized_content,
                source_path UNINDEXED,
                page_num UNINDEXED,
                chunk_index UNINDEXED,
                tokenize=unicode61
            );
            """
        )
        self._conn.commit()

    def clear(self):
        """Limpia el índice actual."""
        if self._conn:
            self._conn.execute("DELETE FROM chunks;")
            self._conn.commit()
        self._doc_path = ""
        self._total_chunks = 0
        self._total_chars = 0

    @property
    def has_index(self) -> bool:
        return self._total_chunks > 0

    @property
    def total_chunks(self) -> int:
        return self._total_chunks

    @property
    def total_chars(self) -> int:
        return self._total_chars

    @property
    def document_path(self) -> str:
        return self._doc_path

    def index_document(self, path: str) -> int:
        """
        Extrae e indexa un archivo (.pdf, .md, .txt) dividiéndolo en fragmentos
        con su respectivo contexto de página / diapositiva.
        Retorna la cantidad de fragmentos indexados.
        """
        if not os.path.exists(path):
            raise FileNotFoundError(f"El archivo no existe: {path}")

        self.clear()
        self._doc_path = path

        ext = path.lower()
        chunks: List[Dict[str, Any]] = []

        if ext.endswith(".pdf"):
            chunks = self._chunk_pdf(path)
        else:
            chunks = self._chunk_text_file(path)

        if not chunks:
            return 0

        cur = self._conn.cursor()
        for c in chunks:
            content = c["content"]
            norm = _normalizar_texto(content)
            cur.execute(
                """
                INSERT INTO chunks (content, normalized_content, source_path, page_num, chunk_index)
                VALUES (?, ?, ?, ?, ?)
                """,
                (content, norm, path, c.get("page_num", 0), c.get("chunk_index", 0))
            )
            self._total_chars += len(content)

        self._conn.commit()
        self._total_chunks = len(chunks)
        logger.info(f"Micro-RAG indexó {self._total_chunks} fragmentos de {os.path.basename(path)}")
        return self._total_chunks

    def _chunk_text_file(self, path: str) -> List[Dict[str, Any]]:
        """Divide un archivo de texto o markdown por párrafos respetando límites de caracteres."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                texto = f.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="latin-1", errors="replace") as f:
                texto = f.read()

        return self._split_text_into_chunks(texto, page_num=1)

    def _chunk_pdf(self, path: str) -> List[Dict[str, Any]]:
        """Extrae páginas de un PDF (diapositivas o documentos) preservando el número de página."""
        try:
            import fitz
            doc = fitz.open(path)
            chunks: List[Dict[str, Any]] = []
            
            for page_idx, page in enumerate(doc):
                page_text = page.get_text().strip()
                if not page_text:
                    continue
                page_chunks = self._split_text_into_chunks(page_text, page_num=page_idx + 1)
                chunks.extend(page_chunks)
                
            doc.close()
            return chunks
        except Exception as e:
            logger.error(f"Error al procesar PDF con PyMuPDF: {e}")
            raise

    def _split_text_into_chunks(self, text: str, page_num: int = 1) -> List[Dict[str, Any]]:
        """Algoritmo de fragmentación basado en párrafos y ventanas con solapamiento."""
        if not text.strip():
            return []

        # Separar preferentemente por párrafos
        parrafos = [p.strip() for p in text.split("\n\n") if p.strip()]
        if not parrafos:
            parrafos = [text.strip()]

        chunks: List[Dict[str, Any]] = []
        current_chunk: List[str] = []
        current_len = 0
        chunk_idx = 1

        for p in parrafos:
            p_len = len(p)
            if current_len + p_len > self.chunk_size and current_chunk:
                chunk_str = "\n\n".join(current_chunk)
                chunks.append({
                    "content": chunk_str,
                    "page_num": page_num,
                    "chunk_index": chunk_idx
                })
                chunk_idx += 1
                # Mantener último fragmento si es pequeño para solapamiento
                if len(current_chunk[-1]) <= self.chunk_overlap:
                    current_chunk = [current_chunk[-1], p]
                    current_len = len(current_chunk[0]) + p_len + 2
                else:
                    current_chunk = [p]
                    current_len = p_len
            else:
                current_chunk.append(p)
                current_len += p_len + 2

        if current_chunk:
            chunk_str = "\n\n".join(current_chunk)
            chunks.append({
                "content": chunk_str,
                "page_num": page_num,
                "chunk_index": chunk_idx
            })

        return chunks

    def search(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        """
        Busca los fragmentos más relevantes respecto a la consulta usando BM25 en FTS5.
        Retorna una lista de diccionarios con contenido, número de página y score.
        """
        if not self.has_index or not query.strip():
            return []

        fts_query = sanitizar_consulta_fts5(query)
        if not fts_query:
            return []

        try:
            cur = self._conn.cursor()
            # FTS5 rank: mientras menor (más negativo), mayor es la relevancia BM25
            cur.execute(
                """
                SELECT content, page_num, chunk_index, rank
                FROM chunks
                WHERE chunks MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, top_k)
            )
            rows = cur.fetchall()
            results = []
            for content, page_num, chunk_index, rank in rows:
                results.append({
                    "content": content,
                    "page_num": page_num,
                    "chunk_index": chunk_index,
                    "score": rank
                })
            return results
        except Exception as e:
            logger.warning(f"Error ejecutando búsqueda Micro-RAG FTS5: {e}")
            return []

    def get_relevant_context(self, query: str, max_chars: int = 2500, top_k: int = 4) -> str:
        """
        Genera el bloque de contexto formateado para el LLM con los fragmentos más afines.
        Incluye citas de origen (p. ej. 'Pág. 3 / Diapositiva 3') para dar trazabilidad al alumno o expositor.
        """
        hits = self.search(query, top_k=top_k)
        if not hits:
            return ""

        partes = []
        acumulado = 0
        for i, hit in enumerate(hits, 1):
            page_info = f" [Pág./Diapositiva {hit['page_num']}]" if hit.get("page_num") else ""
            bloque = f"--- Referencia {i}{page_info} ---\n{hit['content']}"
            if acumulado + len(bloque) > max_chars and partes:
                break
            partes.append(bloque)
            acumulado += len(bloque)

        return "\n\n".join(partes)


# Instancia singleton para compartir entre el controlador y la interfaz
_rag_instance: Optional[MicroRAG] = None

def get_micro_rag() -> MicroRAG:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = MicroRAG()
    return _rag_instance
