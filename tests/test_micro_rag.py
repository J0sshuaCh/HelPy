import unittest
import os
import tempfile
from app.core.micro_rag import MicroRAG, sanitizar_consulta_fts5

class TestMicroRAG(unittest.TestCase):

    def setUp(self):
        self.rag = MicroRAG(chunk_size=200, chunk_overlap=40)

    def tearDown(self):
        self.rag.clear()

    def test_sanitizar_consulta_fts5(self):
        q = "¿Qué es el protocolo TCP/IP y cómo funciona en redes?"
        sanitizado = sanitizar_consulta_fts5(q)
        self.assertIn('"protocolo"', sanitizado)
        self.assertIn('"tcp"', sanitizado)
        self.assertIn('"ip"', sanitizado)
        self.assertIn('"redes"', sanitizado)
        # Stop words no deberían estar
        self.assertNotIn('"que"', sanitizado)
        self.assertNotIn('"el"', sanitizado)

    def test_index_and_search_text(self):
        contenido = (
            "Capítulo 1: Fundamentos de Redes de Computadoras.\n\n"
            "El modelo OSI define 7 capas de abstracción para la comunicación.\n"
            "La capa de transporte utiliza protocolos como TCP y UDP para entrega de datos.\n\n"
            "Capítulo 2: Bases de Datos Relacionales.\n\n"
            "El lenguaje SQL permite realizar consultas mediante SELECT, INSERT y UPDATE.\n"
            "Los índices B-Tree aceleran las consultas en tablas grandes.\n\n"
            "Capítulo 3: Inteligencia Artificial y Machine Learning.\n\n"
            "Los algoritmos supervisados aprenden patrones a partir de datos etiquetados."
        )

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as f:
            f.write(contenido)
            temp_path = f.name

        try:
            chunks_count = self.rag.index_document(temp_path)
            self.assertGreater(chunks_count, 0)
            self.assertTrue(self.rag.has_index)

            # Búsqueda específica de redes
            resultados_redes = self.rag.search("¿Cómo funciona el protocolo TCP en la capa de transporte?")
            self.assertGreater(len(resultados_redes), 0)
            top_hit = resultados_redes[0]["content"]
            self.assertIn("transporte", top_hit.lower())

            # Búsqueda específica de base de datos
            contexto_db = self.rag.get_relevant_context("consultas SQL con índices")
            self.assertIn("SQL", contexto_db)
            self.assertIn("Referencia", contexto_db)

            # Limpiar
            self.rag.clear()
            self.assertFalse(self.rag.has_index)
            self.assertEqual(len(self.rag.search("TCP")), 0)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_llm_client_rag_integration(self):
        from app.core.llm_client import get_llm_client
        from app.core.micro_rag import get_micro_rag

        llm = get_llm_client()
        rag = get_micro_rag()

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as f:
            f.write("Tema: Redes de computadoras.\nEl protocolo TCP garantiza entrega en orden y sin pérdidas.")
            temp_path = f.name

        try:
            rag.index_document(temp_path)
            llm.set_context("Contexto general fallback")

            prompt_generado = llm._build_prompt("¿Cómo funciona el protocolo TCP?")
            self.assertIn("entrega en orden", prompt_generado)
            self.assertIn("Referencia 1", prompt_generado)

            # Limpieza
            llm.clear_context()
            self.assertFalse(rag.has_index)
            self.assertFalse(llm.has_context())
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

if __name__ == '__main__':
    unittest.main()

