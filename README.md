# Jaíne ⚡ — Monitor de inteligência

Site estático com atualização automática diária via GitHub Actions e publicação no GitHub Pages.

## Conteúdo
- Notícias de turismo e ecoturismo.
- Mata Atlântica, Vale do Ribeira e restauração.
- Créditos de carbono, ESG e descarbonização.
- Notícias do Grupo Votorantim e empresas relacionadas.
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

## Fontes e limitações
- Notícias: Google News RSS. O workflow tenta resolver os links para o endereço original do veículo com `googlenewsdecoder`. Se a resolução falhar, o cartão informa que o link direto não está disponível, em vez de enviar o leitor para um redirecionamento do Google.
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
