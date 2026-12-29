# Monitor de notícias — publicação online

Projeto estático com atualização automática diária por GitHub Actions.

## O que está incluído

- `index.html`: interface do monitor (layout original preservado).
- `update_monitor.py`: coleta notícias em feeds RSS do Google News e cotações pelo endpoint público de gráficos do Yahoo Finance.
- `data.json`: dados publicados mais recentes (gerado pelo processo automático).
- `.github/workflows/atualizar.yml`: execução diária às 07h de Brasília (10:00 UTC) e publicação no GitHub Pages.

## Como publicar gratuitamente

1. Entre em https://github.com e crie uma conta, se ainda não tiver.
2. Crie um repositório novo chamado `monitor-jaine` (pode ser público).
3. Envie todos os arquivos e a pasta `.github` deste pacote para a raiz do repositório. A forma mais simples é descompactar o ZIP e usar **Add file → Upload files** no GitHub, arrastando os arquivos e pastas.
4. Vá a **Settings → Pages**. Em **Build and deployment**, selecione **GitHub Actions** como fonte.
5. Abra a aba **Actions**, selecione **Atualizar monitor diariamente** e clique em **Run workflow** para executar a primeira atualização.
6. Quando o processo terminar com sucesso, acesse **Settings → Pages** para encontrar o endereço do site, normalmente `https://SEU-USUARIO.github.io/monitor-jaine/`.

A publicação também é acionada quando `index.html`, `update_monitor.py` ou o workflow são alterados. Depois da primeira execução, o processo agenda atualização diária às 07h (horário de Brasília). O botão na página recarrega o último `data.json` publicado; ele não força uma coleta imediata.

## Fontes e limitações

- Notícias: feeds RSS do Google News, com buscas temáticas em português. O mecanismo pode retornar resultados duplicados, manchetes sem resumo ou deixar de encontrar matérias; revise a relevância editorialmente.
- Cotações: Yahoo Finance Chart API. Dados podem atrasar, depender da disponibilidade do provedor e não substituem cotação oficial/tempo real da B3.
- Cada atualização diária de `data.json` é registrada no histórico de commits do repositório, permitindo consultar versões anteriores pelo GitHub.
- O monitor não usa chave de API nem depende do Claude no navegador.

## Execução local opcional

Requer Python 3.10+ e acesso à internet:

```bash
python update_monitor.py
```

Isso gera/atualiza `data.json` na pasta do projeto.
