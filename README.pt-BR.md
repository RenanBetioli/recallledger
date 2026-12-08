# RecallLedger — guia em português

Ledger local de fatos para aplicações que precisam revisar mudanças de memória. Uma equipe que desenvolve assistentes pode propor informações, aprová-las explicitamente, consultar versões anteriores e remover registros lógicos. É um MVP demonstrativo, sem métricas comerciais inventadas, modelo de IA ou serviço de rede.

**Requisitos:** Python 3.13 e SQLite com FTS5. Sem dependências externas. Rode na pasta do projeto:

```bash
python3.13 -m unittest discover -s tests -v
python3.13 evaluation.py
```

Exemplo com dados sintéticos:

```python
from recallledger import Ledger
s = Ledger('demo.sqlite3')  # caminho definido pela aplicação confiável
p = s.propose('demo', 'cidade', 'Lisboa')
print(s.commit('demo', p))  # added
p = s.propose('demo', 'cidade', 'Porto')
print(s.commit('demo', p))  # updated
print(s.active('demo'))
print(s.export('demo'))    # fatos atuais, revisões, eventos e propostas
print(s.forget('demo', 'cidade'))
s.close()
```

Entradas textuais devem ser codificáveis em UTF-8; entradas inválidas, inclusive datas cuja conversão para UTC ultrapassa o intervalo de `datetime`, geram `ValueError`. A suíte contém 13 testes.

Propostas só entram na memória corrente após `commit`. Mesmo valor e expiração no mesmo escopo/chave retornam `skipped`. Uma mudança adiciona revisão; o chamador define a chave e decide qual informação vale. A expiração aceita data/hora ISO 8601 com fuso, e oculta fatos expirados sem apagá-los. `search` faz busca textual FTS5/BM25 e usa recência para desempate; não é busca semântica. A avaliação sintética manual teve 7 acertos em 8 consultas top-1; `railway` não encontrou `train`. É um teste minúsculo, não uma medição de produção.

**Escopos são rótulos locais, não autenticação.** Qualquer código com acesso ao objeto ou banco pode escolher outro escopo. Não exponha o objeto como serviço multiusuário sem autenticação, autorização e isolamento próprios. O caminho do banco deve vir apenas da configuração confiável, nunca de uma requisição. Use um processo e um escritor; concorrência, migração, backup e recuperação não foram validados. O banco não é criptografado: use permissões de sistema adequadas e não coloque dados reais no exemplo.

`forget` remove registros lógicos da chave no escopo, incluindo propostas, fatos, revisões, eventos e resultados indexados. Isso **não é apagamento físico seguro**: páginas livres, segmentos FTS, journal/WAL, backups, exportações, logs, snapshots e mídia podem manter dados. A expiração também não apaga. O `export` inclui fatos ativos não expirados, todas as revisões e eventos retidos e propostas pendentes; revisões podem incluir dados expirados. Não há API HTTP, extração por LLM, deduplicação semântica ou autenticação. Detalhes completos da API, limites de entrada e arquitetura estão no [README em inglês](README.md).
