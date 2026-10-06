import unittest
from unittest.mock import patch
import sys
from app.core.inference_server import main as run_server

class TestCLIDispatch(unittest.TestCase):
    @patch("app.core.inference_server.serve")
    @patch("llama_cpp.Llama")
    def test_inference_server_main_parses_arguments(self, mock_llama, mock_serve):
        args = ["--model_path", "test_model.gguf", "--port", "5559"]
        exit_code = run_server(args)
        self.assertEqual(exit_code, 0)
        mock_llama.assert_called_once_with(
            model_path="test_model.gguf",
            n_ctx=4096,
            n_threads=None,
            verbose=False
        )
        mock_serve.assert_called_once()

if __name__ == '__main__':
    unittest.main()
