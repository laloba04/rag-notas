"""transformers trae kernels, que puede descargar código del Hub y ejecutarlo al cargar un modelo.
config.py lo desactiva (USE_HUB_KERNELS=NO). Estos tests comprueban que todo lo que puede cargar
modelos importa config, y que lo hace antes que transformers. No cargan ningún modelo."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
ENTRADAS = ["api.py", "evaluate.py", "generate.py", "grafo.py", "ingest.py", "mcp_server.py", "retrieve.py",
            "scripts/prueba_injection.py"]

# Importa el fichero en un proceso limpio y mira qué ha quedado. Si transformers no está cargado y la
# variable ya vale NO, cualquier carga posterior la encuentra puesta.
COMPROBACION = """
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("entrada", sys.argv[1])
spec.loader.exec_module(importlib.util.module_from_spec(spec))
cargados = [m for m in ("transformers", "sentence_transformers") if m in sys.modules]
print("RESULTADO", os.environ.get("USE_HUB_KERNELS"), cargados)
"""


@pytest.fixture(scope="module")
def procesos():
    """Un proceso por fichero, todos a la vez. Con YES en el entorno: config tiene que imponerse."""
    entorno = {**os.environ, "USE_HUB_KERNELS": "YES", "PYTHONPATH": str(RAIZ)}
    lanzados = {f: subprocess.Popen([sys.executable, "-c", COMPROBACION, f], cwd=RAIZ, env=entorno, text=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                for f in ENTRADAS}
    yield lanzados
    for p in lanzados.values():
        p.kill()
        p.wait()


@pytest.mark.parametrize("fichero", ENTRADAS)
def test_kernels_desactivado_antes_de_cargar_transformers(procesos, fichero):
    salida, errores = procesos[fichero].communicate(timeout=60)
    assert "RESULTADO NO []" in salida, salida + errores


def test_todo_el_que_crea_modelos_esta_en_la_lista():
    """Un fichero nuevo que cargue modelos tiene que añadirse a ENTRADAS."""
    crean = {f.relative_to(RAIZ).as_posix() for f in [*RAIZ.glob("*.py"), *RAIZ.glob("scripts/*.py")]
             if any(n in f.read_text(encoding="utf-8")
                    for n in ("SentenceTransformer", "CrossEncoder(", "from transformers", "import transformers"))}
    assert crean and crean <= set(ENTRADAS)
