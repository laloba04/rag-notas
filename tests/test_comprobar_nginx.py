"""Tests de scripts/comprobar_nginx.py: las condiciones de las excepciones de nginx en
.trivyignore.yaml se comprueban solas, sobre los ficheros del repo (y en el CI, sobre nginx -T)."""
import importlib.util
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("comprobar_nginx", RAIZ / "scripts" / "comprobar_nginx.py")
comprobar_nginx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comprobar_nginx)

CONFIGURACION = "\n".join((RAIZ / "web" / f).read_text(encoding="utf-8")
                          for f in ("nginx.conf", "cabeceras-seguridad.conf"))


def test_la_configuracion_del_repo_cumple_las_condiciones():
    assert comprobar_nginx.problemas(CONFIGURACION) == []


@pytest.mark.parametrize("linea, clave", [
    ("mail { server { listen 25; } }", "mail"),
    ("stream { server { listen 53; } }", "stream"),
    ("http2 on;", "http2"),
    ("http3 on;", "http3"),
    ("quic_retry on;", "quic"),
    ("ssl_certificate /etc/cert.pem;", "ssl"),
    ("ssi on;", "ssi"),
    ("mirror /copia;", "mirror"),
    ("auth_request /auth;", "auth_request"),
    ("add_before_body /cabecera.html;", "add_before_body"),
    ("add_after_body /pie.html;", "add_after_body"),
])
def test_detecta_cada_directiva_prohibida(linea, clave):
    texto = CONFIGURACION.replace("server_tokens off;", "server_tokens off;\n    " + linea)
    assert clave in [c for _, c in comprobar_nginx.problemas(texto)]


@pytest.mark.parametrize("parametro, clave", [("ssl", "ssl"), ("http2", "http2"), ("quic", "quic")])
def test_detecta_parametros_de_listen(parametro, clave):
    texto = CONFIGURACION.replace("listen 8080;", f"listen 8080 {parametro};")
    assert [c for _, c in comprobar_nginx.problemas(texto)] == [clave]


def test_no_cuenta_comentarios_ni_cadenas():
    texto = 'listen 8080;\n# ssi on;\nreturn 200 "mirror; http2 on; # ssl";\nproxy_ssl_verify on;'
    assert comprobar_nginx.problemas(texto) == []


def test_falla_en_cerrado_con_la_configuracion_vacia():
    # Si "docker run ... nginx -T" fallara y no llegara nada, no puede dar OK.
    with pytest.raises(ValueError, match="listen"):
        comprobar_nginx.problemas("")


def test_cada_excepcion_de_nginx_esta_protegida_y_lo_dice():
    """Toda excepción de nginx en .trivyignore.yaml tiene su condición en el script y lo nombra."""
    excepciones = yaml.safe_load((RAIZ / ".trivyignore.yaml").read_text(encoding="utf-8"))
    de_nginx = [v for v in excepciones.get("vulnerabilities") or []
                if any("/nginx@" in p for p in v.get("purls", []))]
    for v in de_nginx:
        assert v["id"] in comprobar_nginx.PROTEGIDAS, v["id"]
        assert "scripts/comprobar_nginx.py" in v["statement"], v["id"]
