"""Comprueba que la configuración de nginx sigue cumpliendo las condiciones de las excepciones de
.trivyignore.yaml: que no usa ninguna de las funciones afectadas (mail, stream, HTTP/2, HTTP/3, TLS,
subpeticiones).

Antes esas condiciones solo estaban escritas en un comentario, y una dejó de cumplirse sin que nadie
lo viera (CVE-2026-123634: el commit 4685dd8 añadió "resolver" y no se revisó la excepción). Ahora
fallan solas:

    docker run --rm --entrypoint nginx rag-notas-web:ci -T | python3 scripts/comprobar_nginx.py -
    python3 scripts/comprobar_nginx.py web/nginx.conf web/cabeceras-seguridad.conf

En el CI se pasa sobre la salida de "nginx -T" de la imagen (la configuración efectiva: la de la
imagen base más la nuestra). tests/test_comprobar_nginx.py la pasa sobre los ficheros del repo.
Solo usa la biblioteca estándar, para poder ejecutarse en el runner sin instalar nada.

Desde el 2026-12-25 (nginx 1.30.9) no hay excepciones de nginx. La lista PROHIBIDAS es la de las de
1.30.6 y se queda como guardia para la próxima: una excepción nueva tiene que añadir aquí su condición.
"""
import sys

# Directiva (o parámetro de "listen") prohibida -> excepción de .trivyignore.yaml que la necesita.
# Una directiva también cuenta si empieza por el nombre más "_" (ssl_certificate, ssi_types, quic_retry...).
PROHIBIDAS = {
    "mail": ["CVE-2026-113425"],
    "stream": ["CVE-2026-120967", "CVE-2026-123640"],   # arregladas en 1.30.7; Trivy no las marca
    "http2": ["CVE-2026-123007", "CVE-2026-123633"],
    "http3": ["CVE-2026-121810"],
    "quic": ["CVE-2026-121810"],
    "ssl": ["CVE-2026-118899"],
    # Subpeticiones: el fallo del resolver necesita que el mismo nombre se resuelva a la vez en
    # subpeticiones. Estos son los módulos que las crean.
    "ssi": ["CVE-2026-123634"],
    "mirror": ["CVE-2026-123634"],
    "auth_request": ["CVE-2026-123634"],
    "add_before_body": ["CVE-2026-123634"],
    "add_after_body": ["CVE-2026-123634"],
}

# Vulnerabilidades cuya condición comprueba (las de stream no son excepciones, pero tampoco nos afectan).
PROTEGIDAS = sorted({cve for cves in PROHIBIDAS.values() for cve in cves})


def sentencias(texto):
    """Divide la configuración de nginx en sentencias (listas de palabras), sin comentarios.

    Respeta las comillas: un ';' o un '#' dentro de una cadena no corta nada."""
    palabra, actual, comillas = None, [], None
    i = 0
    while i < len(texto):
        c = texto[i]
        if comillas:
            if c == "\\" and i + 1 < len(texto):
                palabra += texto[i:i + 2]
                i += 2
                continue
            if c == comillas:
                comillas = None
            else:
                palabra += c
        elif c in "\"'" and palabra is None:
            comillas, palabra = c, ""
        elif c == "#" and palabra is None:
            while i < len(texto) and texto[i] != "\n":
                i += 1
            continue
        elif c.isspace() or c in ";{}":
            if palabra is not None:
                actual.append(palabra)
                palabra = None
            if c in ";{}":
                if actual:
                    yield actual
                actual = []
        else:
            palabra = (palabra or "") + c
        i += 1
    if comillas:
        raise ValueError("comillas sin cerrar en la configuración de nginx")
    if palabra is not None:
        actual.append(palabra)
    if actual:
        yield actual


def _prohibida(nombre):
    nombre = nombre.lower()
    for clave in PROHIBIDAS:
        if nombre == clave or nombre.startswith(clave + "_"):
            return clave
    return None


def problemas(texto):
    """Lista de (sentencia, directiva prohibida). Falla en cerrado: sin ningún "listen", error."""
    encontrados, hay_listen = [], False
    for s in sentencias(texto):
        directiva = s[0]
        clave = _prohibida(directiva)
        if clave:
            encontrados.append((" ".join(s), clave))
        if directiva == "listen":
            hay_listen = True
            for parametro in s[1:]:
                clave = _prohibida(parametro)
                if clave:
                    encontrados.append((" ".join(s), clave))
    if not hay_listen:
        raise ValueError("no hay ninguna directiva listen: ¿está vacía la configuración?")
    return encontrados


def main(argumentos):
    if not argumentos:
        print(__doc__)
        return 2
    texto = "\n".join(sys.stdin.read() if a == "-" else open(a, encoding="utf-8").read()
                      for a in argumentos)
    try:
        encontrados = problemas(texto)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    if encontrados:
        for sentencia, clave in encontrados:
            print(f"ERROR: '{sentencia}' usa {clave}: invalida {', '.join(PROHIBIDAS[clave])} "
                  "en .trivyignore.yaml", file=sys.stderr)
        return 1
    print(f"OK: nginx no usa {', '.join(PROHIBIDAS)}. Se siguen cumpliendo las condiciones de "
          f"{', '.join(PROTEGIDAS)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
