"""Reflexion テストの共通フィクスチャ。"""

from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    """テストフィクスチャディレクトリのパスを返す。"""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def lfcli_output_dir(fixtures_dir: Path) -> Path:
    """lf-cli出力モックデータのディレクトリパスを返す。"""
    return fixtures_dir / "lfcli_output"
