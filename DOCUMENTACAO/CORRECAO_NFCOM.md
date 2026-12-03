# Leitura e pareamento de NFCom com boleto

O layout NFCom analisado traz o numero fiscal no rotulo `NOTA FISCAL FATURA Nº`.
O boleto referencia esse mesmo numero em `NFCom - Modelo 62`, mas possui
um numero de cobranca diferente. O PDF fiscal tambem contem linha digitavel.

Antes da correcao, ambos eram classificados como boletos. A nota podia receber
a inscricao estadual como numero e `0,00` como valor, gerando dois lancamentos.

## Comportamento corrigido

- Reconhece o documento auxiliar NFCom mesmo com linha digitavel.
- Le o numero fiscal nos dois PDFs e utiliza essa referencia para pareamento.
- Preserva o numero de cobranca separado, em `pagamento_numero_documento`.
- Le `TOTAL A PAGAR`, emissao, vencimento e referencia mensal da nota.
- Identifica a razao social junto ao CNPJ do emitente, sem usar o titulo fiscal.
- Evita usar a data de processamento como Nosso Numero do boleto.
- Mantem os dois PDFs como anexos de um unico lancamento.
- Rejeita pareamento NFCom com numeros fiscais explicitos diferentes, alem das
  validacoes existentes de fornecedor, empresa e valor.

No modo Automatico, NFCom usa o fluxo existente **Doc. - Contas a pagar**.
Esta correcao nao implementa um formulario fiscal novo em NF-e/CT-e. A selecao
manual do destino e o comportamento das NFS-e continuam com as regras atuais.

O sistema prepara o formulario para conferencia. O envio final continua manual.

## Validacao

Execute `FERRAMENTAS\02_VALIDAR_PROJETO.bat` no Windows ou:

```text
python tests/test_regressoes_v_nfcom.py
```

O teste gera PDFs temporarios com esse layout e cobre leitura, classificacao,
pareamento nas duas ordens, documento individual e divergencias que devem
impedir o vinculo. Os testes usam apenas dados ficticios. Nenhum PDF do usuario foi incluido no repositorio.

## Como testar no aplicativo

1. Use o codigo desta correcao e execute `FERRAMENTAS\01_EXECUTAR_DEV.bat`.
2. Adicione a NFCom e o boleto juntos, mantendo o destino Automatico.
3. Confira um unico item na fila e os dois PDFs relacionados.
4. Prepare o lancamento e confira os dados no Agilize antes do envio manual.

A leitura dos arquivos foi validada localmente. O preenchimento na sessao
autenticada do Agilize e a geracao do instalador Windows precisam ser validados
no ambiente do usuario. Esta entrega nao publica uma nova Release nem muda
`VERSAO.txt`; o publicador existente define a versao ao gerar o instalador.
