# Jaíne ⚡ — Monitor de inteligência

Site estático com atualização automática diária via GitHub Actions e publicação no GitHub Pages.

## Conteúdo
- Notícias de turismo e ecoturismo.
- Mata Atlântica e restauração.
- Seção independente do Vale do Ribeira.
- Próximos eventos relevantes.
- Créditos de carbono, ESG e descarbonização.
- Notícias de 44 empresas e entidades citadas no levantamento societário: empresas do portfólio, subsidiárias, controladas, coligadas, joint ventures e fundos. Cada nome é pesquisado individualmente na seção Grupo Votorantim.
- Radar ampliado de negócios e economia.
- Câmbio de referência USD/BRL e EUR/BRL.
- Frase do dia do site Frase do Dia.
- Relógio de Brasília, data, semana ISO, estação aproximada e fase lunar.
- Menu fixo, voltar ao topo e preparação de report por e-mail.

## Publicação/atualização
1. Envie todos os arquivos e a pasta `.github` para a raiz do repositório GitHub.
2. Em Settings → Pages, selecione GitHub Actions como fonte.
3. Em Actions, execute `Atualizar monitor Jaíne` com `Run workflow`.
4. O workflow atualiza o arquivo `data.json` e publica o site.
5. A execução automática está programada para 07:00 no horário de Brasília.

## Monitoramento do Grupo Votorantim
- A lista pesquisada está no início de `update_monitor.py`, na variável `VOTORANTIM_ENTITIES`. Para incluir uma empresa nova, adicione uma linha com o nome de exibição e os termos de busca.
- A configuração padrão `NEWS_DAYS = 0` não aplica filtro temporal explícito. Para limitar a coleta a um período, altere `NEWS_DAYS` para a quantidade de dias desejada (por exemplo, `90`).
- A participação acionária não significa necessariamente controle. A lista inclui também participações, coligadas, joint ventures e fundos porque o pedido foi monitorar todas as entidades citadas no levantamento anterior.

## Fontes e limitações
- Notícias: Google News RSS. A seção Grupo Votorantim pesquisa individualmente cada entidade cadastrada em `VOTORANTIM_ENTITIES`, sem filtro temporal explícito por padrão (`NEWS_DAYS = 0`). A interface exibe até seis notícias por seção. O coletor remove títulos repetidos entre temas, mantendo a notícia na primeira seção da ordem editorial. O mesmo título não é repetido em outras seções. O workflow tenta resolver os links para o endereço original do veículo com `googlenewsdecoder`. Se a resolução falhar, o cartão informa que o link direto não está disponível. Importante: isso amplia a cobertura, mas não significa literalmente todas as notícias publicadas na internet; o Google News RSS tem limites próprios e pode não indexar determinadas publicações.
- Câmbio: Frankfurter, com taxas de referência do Banco Central Europeu. Não é cotação comercial intradiária, nem preço garantido para compra ou venda de moeda.
- Frase: primeira frase diária disponível em https://frasedodia.net/. O texto é limitado a 24 palavras, com atribuição ao autor e ao site.
- Estação do ano: estimativa por calendário para o hemisfério sul. Fase da lua: estimativa astronômica aproximada, não efeméride oficial.
- E-mail: por ser um site estático gratuito, o botão abre o aplicativo de e-mail do dispositivo com o destinatário e o resumo preenchidos. A pessoa precisa revisar e clicar em Enviar. Nenhum endereço é armazenado.
- O botão de atualizar no site recarrega os dados já publicados. A coleta externa é executada pelo GitHub Actions, uma vez ao dia ou manualmente pela aba Actions.

## Execução local opcional
Requer Python 3.11+ e internet:

```bash
pip install googlenewsdecoder==0.2.2
python update_monitor.py
```


## Atualizações desta versão

- Exibe até seis notícias em cada seção.
- Inclui uma seção independente para o Vale do Ribeira.
- Inclui a agenda de próximos eventos relevantes antes do Radar de negócios.
- Permite alternar entre modo claro e escuro; a preferência fica salva no navegador.
- Remove títulos repetidos entre seções durante a coleta.
- O cabeçalho mostra saudação, data e relógio dinâmicos no horário de Brasília.

A seção de eventos depende do que estiver indexado nos feeds consultados. Confirme datas, local e inscrições diretamente na publicação original.


## Organização atual

As seções são exibidas nesta ordem: Turismo, Vale do Ribeira, Mata Atlântica, Carbono, Votorantim e Próximos eventos. O Radar de negócios foi removido. Cada tema geral exibe até seis manchetes sem resumo. A seção Votorantim agrupa até três notícias por empresa, publicadas nos últimos 30 dias; empresas sem resultados nesse período não aparecem. A agenda exige uma data futura explícita no texto indexado.
