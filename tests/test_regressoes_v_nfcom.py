"""NFCom com linha digitavel: um lancamento fiscal e dois anexos.

Os PDFs de teste sao gerados temporariamente; nenhum documento do usuario
precisa ser distribuido com o projeto. Nao acessa o Agilize.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from batch import agrupar_documentos
from pdf_reader import (
    _achar_emissao, _achar_nosso_numero, _achar_numero_nota,
    _achar_valor, classificar_pdfs, extrair_dados, validar_consistencia,
)
from agilize_batch import resolver_tipo_destino


NOTA = """DOCUMENTO AUXILIAR DA NOTA FISCAL FATURA DE SERVIÇOS DE COMUNICAÇÃO ELETRÔNICA
EMITENTE FICTICIO LTDA
RUA DE EXEMPLO, 100
12.345.678/0001-95
123456789
NOTA FISCAL FATURA Nº: 000012345
SÉRIE: 002
DATA DE EMISSÃO: 02/12/2026
TOMADOR FICTICIO LTDA
CNPJ/CPF: 11.222.333/0001-81
CÓDIGO DO CLIENTE: 98765
PERÍODO: 01/11/2026 a 30/11/2026
REFERÊNCIA: 11/2026
VENCIMENTO: 10/12/2026
TOTAL A PAGAR: R$ 42,50
ITENS DA FATURA
12,50
10,00
20,00
VALOR TOTAL NFF
TOTAL BASE DE CÁLCULO
VALOR ICMS
VALOR ISENTO
VALOR OUTROS
42,50
22,50
3,83
0,00
0,00
75691.00000 00000.000000 00000.000000 0 00000000004250
"""

BOLETO = """FATURA DE PRESTAÇÃO DE SERVIÇO
Emitente Ficticio Ltda
TOMADOR FICTICIO LTDA
CPF/CNPJ: 11.222.333/0001-81
VENCIMENTO
10/12/2026
VALOR TOTAL
R$ 42,50
Pagável em qualquer banco até o vencimento
Beneficiário
Emitente Ficticio Ltda
Data do documento
02/12/2026
Nº documento
678.901
Data processamento
Nosso Número
02/12/2026
0123456-7
(=) Valor Documento
42,50
Ficha de Compensação
Nota Fiscal Fatura de Serviços de Comunicação Eletrônica (NFCom) - Modelo 62: Nº: 000012345 Série: 002
Emitente Ficticio Ltda
Item
Cód
Descrição
CFOP
CNPJ: 12.345.678/0001-95
Valor Total NFF
R$ 42,50
75691.00000 00000.000000 00000.000000 0 00000000004250
"""


def criar_pdf(path, texto):
    with fitz.open() as doc:
        for inicio in range(0, len(texto.splitlines()), 35):
            page = doc.new_page()
            lines = texto.splitlines()[inicio:inicio + 35]
            restante = page.insert_textbox(fitz.Rect(20, 20, 575, 820), "\n".join(lines), fontsize=8)
            assert restante >= 0, "O texto de teste precisa caber no PDF"
        doc.save(path)
    return path


class NFComTests(unittest.TestCase):
    def setUp(self):
        empresas = patch.dict("pdf_reader.EMPRESAS", {
            "11.222.333/0001-81": (999, "TOMADOR FICTICIO LTDA"),
            "11.222.333/0002-62": (998, "OUTRO TOMADOR FICTICIO LTDA"),
        }, clear=True)
        empresas.start()
        self.addCleanup(empresas.stop)
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        # Nomes deliberadamente sem numero fiscal e sem identificacao do papel.
        self.nota = criar_pdf(base / "arquivo_a.pdf", NOTA)
        self.boleto = criar_pdf(base / "arquivo_b.pdf", BOLETO)

    def test_numero_fiscal_independe_do_numero_da_cobranca(self):
        self.assertEqual(_achar_numero_nota(NOTA), "12345")
        self.assertEqual(_achar_numero_nota(BOLETO), "12345")
        self.assertEqual(_achar_emissao(NOTA), "2026-12-02")
        self.assertEqual(_achar_valor(NOTA), "42,50")
        self.assertEqual(_achar_nosso_numero(BOLETO), "0123456-7")

    def test_pareamento_e_extracao_nas_duas_ordens(self):
        for paths in ([self.nota, self.boleto], [self.boleto, self.nota]):
            with self.subTest(paths=paths):
                self.assertEqual(classificar_pdfs(paths), (self.nota, self.boleto))
                grupos = agrupar_documentos(paths)
                self.assertEqual(len(grupos), 1)
                grupo = grupos[0]
                self.assertEqual(grupo.numero, "12345")
                self.assertEqual(set(grupo.paths), {self.nota, self.boleto})
                self.assertEqual(grupo.nota_pdf, self.nota)
                self.assertEqual(grupo.pagamento_pdf, self.boleto)
                self.assertEqual(grupo.tipo_sugerido, "documentos")
                self.assertEqual(resolver_tipo_destino("auto", grupo.tipo_sugerido, grupo.dados), "documentos")
                dados = grupo.dados
                self.assertEqual(dados.valor, "42,50")
                self.assertEqual(dados.emissao, "2026-12-02")
                self.assertEqual(dados.vencimento, "2026-12-10")
                self.assertEqual(dados.company_cnpj, "11.222.333/0001-81")
                self.assertEqual(dados.company_id, 999)
                self.assertEqual(dados.provider_cnpj, "12.345.678/0001-95")
                self.assertEqual(dados.provider_name.upper(), "EMITENTE FICTICIO LTDA")
                self.assertEqual(dados.pagamento_numero_documento, "678.901")
                self.assertEqual(dados.nosso_numero, "0123456-7")
                self.assertEqual(dados.referencia_periodo, "Novembro/2026")
                self.assertEqual(dados.banco_codigo, "756")
                self.assertEqual(validar_consistencia(dados, NOTA), [])
                self.assertEqual(grupo.avisos, [])

    def test_documento_fiscal_sozinho_nao_utiliza_zeros_dos_tributos(self):
        dados, _, _ = extrair_dados(self.nota, self.nota)
        self.assertEqual(dados.numero, "12345")
        self.assertEqual(dados.valor, "42,50")
        self.assertEqual(dados.pagamento_valor, "42,50")
        self.assertEqual(dados.provider_name, "EMITENTE FICTICIO LTDA")

    def test_boleto_sozinho_utiliza_numero_da_nota_referenciada(self):
        dados, _, _ = extrair_dados(self.boleto, self.boleto)
        self.assertEqual(dados.numero, "12345")
        self.assertEqual(dados.valor, "42,50")

    def test_nao_pareia_referencia_fiscal_divergente_mesmo_com_valor_igual(self):
        outro = criar_pdf(Path(self.tmp.name) / "outro.pdf", BOLETO.replace("000012345", "000012346"))
        self.assertEqual(len(agrupar_documentos([self.nota, outro])), 2)

    def test_nao_pareia_valor_ou_empresa_divergente(self):
        for texto in (BOLETO.replace("42,50", "99,90"),
                      BOLETO.replace("11.222.333/0001-81", "11.222.333/0002-62")):
            with self.subTest(texto=texto):
                outro = criar_pdf(Path(self.tmp.name) / "divergente.pdf", texto)
                self.assertEqual(len(agrupar_documentos([self.nota, outro])), 2)

    def test_nfse_existente_preservada(self):
        self.assertEqual(_achar_numero_nota("Número da NFS-e\n0002657"), "2657")
        self.assertEqual(_achar_nosso_numero("Nosso Número\n00006183-6"), "00006183-6")


if __name__ == "__main__":
    unittest.main()
