"""Congela el historial en JSON Lines.

Regresiones que evita: secretos escritos en claro, un archivo que crece sin límite, una línea dañada
que impide leer las demás, o un enmascarado tan lento que el hook agote su plazo de 10 segundos.

Autor: Nicolás Cano Leal
Fecha: 27 de diciembre 2026
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from automode.adapters.outbound import historial_jsonl
from automode.adapters.outbound.historial_jsonl import HistorialJsonl, ocultar_secretos
from automode.domain.modelos import Accion, Registro


def _registro(texto: str = "ls", herramienta: str = "Bash") -> Registro:
    return Registro(
        datetime(2026, 12, 27, tzinfo=UTC),
        herramienta,
        texto,
        "C:/x",
        "s",
        "reglas",
        Accion.PERMITIR,
        "m",
        "r",
    )


@pytest.mark.parametrize(
    ("texto", "secreto"),
    [
        ("curl -H 'Authorization: Bearer abc.def.ghi' x", "abc.def.ghi"),
        ("export DB_PASSWORD=hunter2", "hunter2"),
        ('{"api_key": "zzz999"}', "zzz999"),
        ("X-AutoMode-Token: tok123", "tok123"),
        ("psql postgres://user:clave123@host/db", "clave123"),
        ("git clone https://x/ ghp_abcdefghij1234567890", "ghp_abcdefghij1234567890"),
        ("echo AKIAABCDEFGHIJKLMNOP", "AKIAABCDEFGHIJKLMNOP"),
    ],
)
def test_secretos_tapados_en_el_archivo(tmp_path: Path, texto: str, secreto: str) -> None:
    ruta = tmp_path / "h.jsonl"

    HistorialJsonl(ruta).agregar(_registro(texto))

    contenido = ruta.read_text(encoding="utf-8")
    assert secreto not in contenido
    assert "***" in contenido


def test_texto_normal_no_se_altera() -> None:
    assert ocultar_secretos("git status && ls -la") == "git status && ls -la"


def test_enmascarar_un_comando_largo_no_agota_el_plazo_del_hook() -> None:
    comando = "echo " + "A" * 10_000  # p. ej. un base64 en un heredoc
    inicio = time.perf_counter()

    ocultar_secretos(comando)

    assert time.perf_counter() - inicio < 1.0


def test_texto_recortado(tmp_path: Path) -> None:
    historial = HistorialJsonl(tmp_path / "h.jsonl")

    historial.agregar(_registro("a b " * 1000))

    assert len(historial.ultimos(1)[0].texto) == historial_jsonl.LARGO_TEXTO


def test_ida_y_vuelta_de_la_mas_nueva_a_la_mas_vieja(tmp_path: Path) -> None:
    historial = HistorialJsonl(tmp_path / "sub" / "h.jsonl")
    registros = [_registro(t) for t in ("uno", "dos", "tres")]
    for registro in registros:
        historial.agregar(registro)

    assert historial.ultimos(2) == [registros[2], registros[1]]
    assert historial.ultimos(10) == registros[::-1]


def test_sin_archivo_no_hay_registros(tmp_path: Path) -> None:
    assert HistorialJsonl(tmp_path / "h.jsonl").ultimos(5) == []


def test_lineas_danadas_se_omiten(tmp_path: Path) -> None:
    ruta = tmp_path / "h.jsonl"
    historial = HistorialJsonl(ruta)
    historial.agregar(_registro("bueno"))
    with ruta.open("ab") as archivo:
        archivo.write(b'{"cortada": \n[1]\n"x"\n{}\n\n\xff\xfe\n')
        archivo.write(b'{"momento": "ayer", "accion": "permitir"}\n')
        archivo.write(b'{"momento": "2026-12-27T00:00:00+00:00", "accion": "quizas"}\n')
    historial.agregar(_registro("otro"))

    assert [r.texto for r in historial.ultimos(10)] == ["otro", "bueno"]


def test_rota_a_un_unico_respaldo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(historial_jsonl, "TAMANO_MAXIMO", 10)
    historial = HistorialJsonl(tmp_path / "h.jsonl")

    for texto in ("uno", "dos", "tres"):
        historial.agregar(_registro(texto))

    assert sorted(p.name for p in tmp_path.iterdir()) == ["h.jsonl", "h.jsonl.1"]
    assert [r.texto for r in historial.ultimos(10)] == ["tres"]
    assert "dos" in (tmp_path / "h.jsonl.1").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "texto",
    [
        "mysql --password hunter2",
        "curl -u usuario:hunter2 https://ejemplo.cl",
        "curl -H 'Authorization: Basic hunter2'",
        "DB_PASSWORD='a b hunter2'",
    ],
)
def test_tapa_formas_de_secreto_que_antes_se_filtraban(texto: str) -> None:
    assert "hunter2" not in ocultar_secretos(texto)
