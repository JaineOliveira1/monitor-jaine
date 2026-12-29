#!/usr/bin/env python3
"""Atualiza notícias e indicadores do Monitor Jaíne."""
import difflib
import json
import re
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'data.json'
TZ = ZoneInfo('America/Sao_Paulo')
UA = 'Mozilla/5.0 (compatible; MonitorJaine/2.0; +https://github.com/)'

NEWS_DAYS = 30  # Prioridade para notícias recentes.
NEWS_FALLBACK_DAYS = 60  # Amplia a busca se não houver quatro notícias recentes.
EVENTS_LOOKBACK_DAYS = 365  # Eventos futuros podem ser anunciados com bastante antecedência.
MIN_NEWS_PER_SECTION = 4
MAX_NEWS_PER_SECTION = 6

QUERIES = {
    'turismo': [
        'turismo Brasil ecoturismo turismo de natureza parques reservas naturais',
        'notícias turismo Brasil hotelaria hospedagem ocupação hoteleira viagens',
        'mercado de turismo Brasil destinos experiências turismo sustentável',
        'turismo de aventura parques nacionais trilhas observação de aves Brasil',
        'Embratur turismo internacional Brasil dados visitantes destinos 2026',
        'ABETA turismo de aventura ecoturismo Brasil parques natureza',
    ],
    'vale_ribeira': [
        'Vale do Ribeira notícias desenvolvimento regional municípios Registro SP',
        'turismo Vale do Ribeira Iguape Cananéia Eldorado Iporanga Apiaí',
        'Registro SP notícias economia infraestrutura cultura Vale do Ribeira',
        'Pariquera-Açu Jacupiranga Cajati Juquiá Miracatu Sete Barras notícias',
        'Vale do Ribeira agricultura familiar comunidades tradicionais quilombolas notícias',
        'conservação ambiental Mata Atlântica Vale do Ribeira políticas públicas pesquisa',
    ],
    'mata': [
        'Mata Atlântica notícias conservação biodiversidade restauração florestal Brasil',
        'Lei da Mata Atlântica desmatamento recuperação vegetação nativa 2026',
        'Fundação SOS Mata Atlântica dados desmatamento restauração monitoramento',
        'reflorestamento restauração ecológica espécies nativas corredores ecológicos Brasil',
        'unidades de conservação RPPN parques Mata Atlântica pesquisa biodiversidade',
        'viveiros sementes nativas restauração florestal pagamento serviços ambientais',
    ],
    'carbono': [
        'mercado de carbono Brasil créditos carbono SBCE regulamentação 2026',
        'Sistema Brasileiro de Comércio de Emissões SBCE mercado regulado notícias',
        'créditos de carbono mercado voluntário Brasil projetos certificação integridade',
        'carbono florestal soluções baseadas na natureza Brasil empresas notícias',
        'descarbonização indústria Brasil emissões ESG transição energética 2026',
        'mercado carbono CORSIA CBAM sustentabilidade finanças verdes empresas Brasil',
    ],
    'eventos': [
        'eventos {next_year} turismo Brasil congresso feira agenda data inscrições',
        'calendário {next_year} eventos turismo sustentável ecoturismo Brasil congresso encontro',
        'eventos {next_year} meio ambiente conservação biodiversidade restauração florestal Brasil',
        'feiras congressos seminários sustentabilidade {next_year} São Paulo Brasil calendário',
        'Vale do Ribeira agenda de eventos {next_year} festival feira turismo cultura',
        'janeiro fevereiro março {next_year} eventos turismo natureza meio ambiente negócios Brasil',
    ],
}

# Empresas, subsidiárias, coligadas, joint ventures e fundos citados no levantamento
# societário anterior. Cada nome é pesquisado separadamente para não deixar empresas
# menores de fora da coleta por causa de uma busca genérica por "Votorantim".
VOTORANTIM_ENTITIES = [
    ('Votorantim S.A.', ['"Votorantim S.A."']),
    ('Votorantim Cimentos', ['"Votorantim Cimentos"']),
    ('Banco BV / Banco Votorantim', ['"Banco BV"', '"Banco Votorantim"']),
    ('Citrosuco', ['"Citrosuco"']),
    ('Acerbrag', ['"Acerbrag"']),
    ('Altre', ['"Altre" Votorantim', '"Altre Empreendimentos"']),
    ('23S Capital', ['"23S Capital"']),
    ('Reservas Votorantim', ['"Reservas Votorantim"']),
    ('Auren Energia', ['"Auren Energia"']),
    ('Motiva', ['"Motiva Infraestrutura de Mobilidade"', '"Motiva" rodovias']),
    ('Hypera Pharma / Hypera S.A.', ['"Hypera Pharma"', '"Hypera S.A."']),
    ('CBA / Companhia Brasileira de Alumínio', ['"Companhia Brasileira de Alumínio"', '"CBA" alumínio']),
    ('Nexa Resources', ['"Nexa Resources"', '"Nexa Recursos Minerais"']),
    ('Altre Real Estate Investments LLC', ['"Altre Real Estate Investments"']),
    ('Altre Aurum Owner LLC', ['"Altre Aurum Owner"']),
    ('Altre RBP Owner LLC', ['"Altre RBP Owner"']),
    ('Altre 2100 McKinney Acquisition LLC', ['"Altre 2100 McKinney"']),
    ('Cementos Artigas', ['"Cementos Artigas"']),
    ('Floen S.A.', ['"Floen S.A." Votorantim']),
    ('Janssen Capital B.V.', ['"Janssen Capital" Votorantim']),
    ('Nexa Resources Atacocha', ['"Nexa Resources Atacocha"']),
    ('Nexa Resources Cajamarquilla', ['"Nexa Resources Cajamarquilla"']),
    ('Nexa Resources Perú', ['"Nexa Resources Perú"']),
    ('Silcar Empreendimentos', ['"Silcar Empreendimentos"']),
    ('St. Marys Cement', ['"St. Marys Cement"']),
    ('Votorantim Cement North America', ['"Votorantim Cement North America"']),
    ('Votorantim Cimentos EA Inversiones', ['"Votorantim Cimentos EA Inversiones"']),
    ('Votorantim Cimentos International', ['"Votorantim Cimentos International"']),
    ('Votorantim Cimentos N/NE', ['"Votorantim Cimentos N/NE"']),
    ('Votorantim Finanças', ['"Votorantim Finanças"']),
    ('Great Lakes Slag', ['"Great Lakes Slag"']),
    ('Cementos Avellaneda', ['"Cementos Avellaneda"']),
    ('Cementos Especiales de las Islas', ['"Cementos Especiales de las Islas"']),
    ('Enercan / Campos Novos Energia', ['"Enercan" "Campos Novos"']),
    ('DBOAT I Fundo de Investimento', ['"DBOAT I" Votorantim']),
    ('Citrosuco NL B.V.', ['"Citrosuco NL"']),
    ('Grundy-River Holdings', ['"Grundy-River Holdings"']),
    ('Hutton Transport', ['"Hutton Transport"']),
    ('Juntos Somos Mais', ['"Juntos Somos Mais"']),
    ('Midway Group LLC', ['"Midway Group" cimento']),
    ('RMC Leasing LLC', ['"RMC Leasing" cimento']),
    ('GPIF 2100 McKinney Partners', ['"GPIF 2100 McKinney"']),
    ('Fundo Hexágono VC Multimercado', ['"Fundo Hexágono VC"']),
    ('Odessa Renda Fixa Crédito Privado', ['"Odessa Renda Fixa" Votorantim']),
]


def get_bytes(url, timeout=25):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def clean(value):
    value = re.sub(r'<[^>]+>', ' ', value or '')
    return re.sub(r'\s+', ' ', unescape(value)).strip()


def normalize_title(title):
    """Normaliza títulos para comparar manchetes com pequenas diferenças."""
    title = unicodedata.normalize('NFKD', title or '')
    title = ''.join(char for char in title if not unicodedata.combining(char))
    title = title.casefold()
    return re.sub(r'[^a-z0-9]+', ' ', title).strip()


def canonical_url(url):
    """Remove parâmetros de rastreamento sem apagar parâmetros do artigo."""
    if not url:
        return ''
    try:
        parsed = urllib.parse.urlsplit(url.strip())
        tracking = {'fbclid', 'gclid', 'ved', 'usg', 'oc', 'ocid', 'hl', 'gl', 'ceid'}
        params = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        params = [
            (key, value) for key, value in params
            if not key.lower().startswith('utm_') and key.lower() not in tracking
        ]
        return urllib.parse.urlunsplit((
            parsed.scheme.lower(), parsed.netloc.lower(),
            parsed.path.rstrip('/'), urllib.parse.urlencode(sorted(params)), ''
        ))
    except Exception:
        return url.strip().rstrip('/')


def is_duplicate_news(news, existing, threshold=0.92):
    """Compara URL canônica e similaridade dos títulos."""
    title = normalize_title(news.get('titulo', ''))
    url = canonical_url(news.get('url') or news.get('url_google'))
    for previous in existing:
        previous_url = canonical_url(previous.get('url') or previous.get('url_google'))
        if url and previous_url and url == previous_url:
            return True
        previous_title = normalize_title(previous.get('titulo', ''))
        if title and previous_title:
            if title == previous_title:
                return True
            if difflib.SequenceMatcher(None, title, previous_title).ratio() >= threshold:
                return True
    return False



def parse_event_date(text, today):
    """Retorna uma data de evento explícita no texto, se houver."""
    months = {'janeiro':1,'fevereiro':2,'março':3,'marco':3,'abril':4,'maio':5,'junho':6,
              'julho':7,'agosto':8,'setembro':9,'outubro':10,'novembro':11,'dezembro':12}
    candidates = []
    mentioned_years = sorted({int(year) for year in re.findall(r'\b20\d{2}\b', text)})
    for m in re.finditer(r'\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b', text):
        try: candidates.append(datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date())
        except ValueError: pass
    for m in re.finditer(r'\b(20\d{2})-(\d{1,2})-(\d{1,2})\b', text):
        try: candidates.append(datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date())
        except ValueError: pass
    for m in re.finditer(r'\b(\d{1,2})\s+de\s+([a-zç]+)(?:\s+de\s+(20\d{2}))?\b', text.casefold()):
        month = months.get(m.group(2))
        if month:
            if m.group(3):
                year = int(m.group(3))
            else:
                future_years = [year for year in mentioned_years if year >= today.year]
                year = future_years[0] if future_years else today.year
            try:
                d = datetime(year, month, int(m.group(1))).date()
                candidates.append(d)
            except ValueError: pass
    future = [d for d in candidates if d >= today]
    return min(future) if future else None


def fetch_news():
    now = datetime.now(timezone.utc)
    today_local = datetime.now(TZ).date()
    result = {key: [] for key in QUERIES}
    company_seen = {company: {} for company, _ in VOTORANTIM_ENTITIES}
    seen = {key: {} for key in QUERIES}

    def collect_query(section, query, company=None, lookback_days=NEWS_DAYS):
        """Coleta um feed; lookback_days controla a idade máxima da publicação."""
        query_text = f'{query} when:{lookback_days}d'
        rss = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({
            'q': query_text, 'hl': 'pt-BR', 'gl': 'BR', 'ceid': 'BR:pt-419'
        })
        try:
            root_xml = ET.fromstring(get_bytes(rss))
            for item in root_xml.findall('./channel/item'):
                title = clean(item.findtext('title'))
                link = (item.findtext('link') or '').strip()
                source = clean(item.findtext('source')) or 'Fonte não identificada'
                desc = clean(item.findtext('description'))
                pub = item.findtext('pubDate')
                if not title or not link:
                    continue
                try:
                    dt = parsedate_to_datetime(pub).astimezone(timezone.utc) if pub else None
                except Exception:
                    dt = None
                # Sem data de publicação confiável, não tratamos o item como notícia recente.
                if dt is None or dt < now - timedelta(days=lookback_days):
                    continue

                event_date = None
                if section == 'eventos':
                    event_date = parse_event_date(title + ' ' + desc, today_local)
                    if event_date is None:
                        continue

                key = normalize_title(title)
                if not key:
                    continue
                target = company_seen[company] if company else seen[section]
                if key in target:
                    continue
                row = {
                    'titulo': title,
                    'resumo': desc[:420],
                    'fonte': source,
                    'data': dt.astimezone(TZ).strftime('%d/%m/%Y'),
                    'url_google': link,
                    'url': None,
                    'categoria': company or 'Notícia',
                    '_ts': dt.timestamp(),
                }
                if event_date:
                    row['data_evento'] = event_date.strftime('%d/%m/%Y')
                target[key] = row
        except Exception as exc:
            print(f'RSS falhou ({section} / {query} / {lookback_days} dias): {exc}')

    def unique_sorted(rows):
        unique = []
        for row in sorted(rows, key=lambda item: item['_ts'], reverse=True):
            if not is_duplicate_news(row, unique):
                unique.append(row)
        return unique

    # Busca principal: últimos 30 dias para temas editoriais e até 365 dias
    # para anúncios de eventos que ainda tenham uma data futura explícita.
    for section, queries in QUERIES.items():
        lookback = EVENTS_LOOKBACK_DAYS if section == 'eventos' else NEWS_DAYS
        for query in queries:
            query = query.format(current_year=today_local.year, next_year=today_local.year + 1)
            collect_query(section, query, lookback_days=lookback)

    # Se a primeira busca não atingir quatro notícias distintas, amplia a janela
    # dos temas editoriais para 60 dias. Não inventa nem duplica notícias para
    # preencher a quantidade.
    for section, queries in QUERIES.items():
        if section == 'eventos':
            continue
        initial_count = len(unique_sorted(seen[section].values()))
        if initial_count < MIN_NEWS_PER_SECTION:
            print(f'{section}: {initial_count} notícias em {NEWS_DAYS} dias; ampliando para {NEWS_FALLBACK_DAYS} dias.')
            for query in queries:
                collect_query(section, query, lookback_days=NEWS_FALLBACK_DAYS)

    # Busca individual das empresas do grupo. Mantém o limite próprio de duas.
    for company, company_queries in VOTORANTIM_ENTITIES:
        for query in company_queries:
            collect_query('votorantim', query, company=company, lookback_days=30)

    priority = ['turismo', 'vale_ribeira', 'mata', 'carbono', 'eventos']
    globally_seen = []
    for section in priority:
        unique_rows = []
        for row in unique_sorted(seen[section].values()):
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
        result[section] = unique_rows[:MAX_NEWS_PER_SECTION]

    grouped_companies = []
    for company, _ in VOTORANTIM_ENTITIES:
        unique_rows = []
        for row in unique_sorted(company_seen[company].values()):
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
            if len(unique_rows) == 2:
                break
        if unique_rows:
            grouped_companies.append({'empresa': company, 'noticias': unique_rows})
    result['votorantim'] = grouped_companies

    # Resolver links originais para todos os itens, incluindo subseções empresariais.
    all_items = [item for section in priority for item in result[section]]
    all_items += [item for group in grouped_companies for item in group['noticias']]
    google_links = [item['url_google'] for item in all_items]
    try:
        from googlenewsdecoder import gnewsdecoder
        for offset in range(0, len(google_links), 40):
            batch = google_links[offset:offset + 40]
            decoded = gnewsdecoder(batch, interval=0.25, timeout=18)
            if isinstance(decoded, dict):
                decoded = [decoded]
            for item, answer in zip(all_items[offset:offset + 40], decoded or []):
                if answer and answer.get('success'):
                    candidate = answer.get('decoded_url')
                    if isinstance(candidate, str) and candidate.startswith('https://'):
                        item['url'] = candidate
    except Exception as exc:
        print(f'Não foi possível resolver alguns links do Google News: {exc}')

    # Segunda deduplicação após a resolução dos endereços originais.
    globally_seen = []
    for section in priority:
        unique_rows = []
        for row in unique_sorted(result[section]):
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
        result[section] = unique_rows[:MAX_NEWS_PER_SECTION]

    filtered_groups = []
    for group in result['votorantim']:
        unique_rows = []
        for row in unique_sorted(group['noticias']):
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
            if len(unique_rows) == 2:
                break
        if unique_rows:
            filtered_groups.append({'empresa': group['empresa'], 'noticias': unique_rows})
    result['votorantim'] = filtered_groups

    for section in priority:
        count = len(result[section])
        print(f'Notícias finais — {section}: {count}')
        if count < MIN_NEWS_PER_SECTION:
            print(f'ATENÇÃO: {section} terminou com {count}; a meta é {MIN_NEWS_PER_SECTION}. O RSS não retornou quatro notícias distintas e válidas.')
    print(f'Empresas/entidades com notícias recentes na seção Votorantim: {len(filtered_groups)}')

    for item in [item for section in priority for item in result[section]] + [item for group in filtered_groups for item in group['noticias']]:
        item.pop('_ts', None)
        item.pop('url_google', None)
        item.pop('resumo', None)
    return result


def fetch_rate(base):
    urls = [
        f'https://api.frankfurter.dev/v1/latest?base={base}&symbols=BRL',
        f'https://api.frankfurter.app/latest?from={base}&to=BRL',
    ]
    for url in urls:
        try:
            payload = json.loads(get_bytes(url, timeout=20))
            rate = payload.get('rates', {}).get('BRL')
            if rate:
                return {'moeda': base, 'par': f'{base}/BRL', 'valor': float(rate), 'data': payload.get('date'), 'fonte': 'Frankfurter / Banco Central Europeu'}
        except Exception as exc:
            print(f'Câmbio {base} indisponível nesta fonte: {exc}')
    return {'moeda': base, 'par': f'{base}/BRL', 'valor': None, 'data': None, 'fonte': 'Indisponível'}


def main():
    news = fetch_news()
    exchange = [fetch_rate('USD'), fetch_rate('EUR')]
    # Registrar a hora de conclusão da coleta, não apenas a hora de início.
    now = datetime.now(TZ)
    tracked_sections = ['turismo', 'vale_ribeira', 'mata', 'carbono', 'eventos']
    counts = {section: len(news.get(section, [])) for section in tracked_sections}
    below_minimum = [section for section, count in counts.items() if count < MIN_NEWS_PER_SECTION]
    notice = (
        'Notícias: Google News RSS. Meta de 4 a 6 notícias distintas por tema, sem repetição entre seções. '
        'A busca prioriza publicações dos últimos 30 dias; quando não encontra quatro itens válidos, '
        'amplia a janela para até 60 dias. Próximos eventos: anúncios publicados nos últimos 365 dias, '
        'somente quando a data futura do evento está explícita no título ou na descrição. '
        'A meta depende da disponibilidade de notícias relevantes e distintas nos feeds; o sistema não cria '
        'itens artificiais para completar a quantidade. Votorantim: até duas notícias por empresa/entidade, '
        'publicadas nos últimos 30 dias. Links originais são resolvidos quando disponíveis. '
        'Câmbio: referência do Banco Central Europeu via Frankfurter; pode não refletir a cotação comercial em tempo real.'
    )
    if below_minimum:
        notice += ' Atenção: nesta coleta, o RSS retornou menos de quatro itens válidos em: ' + ', '.join(below_minimum) + '.'

    payload = {
        'generated_at': now.isoformat(timespec='seconds'),
        'generated_label': now.strftime('%d/%m/%Y às %H:%M'),
        'timezone': 'America/Sao_Paulo',
        'news': news,
        'exchange': exchange,
        'notice': notice,
        'news_counts': counts,
    }
    temp_out = OUT.with_suffix('.json.tmp')
    temp_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    temp_out.replace(OUT)
    print('Arquivo atualizado:', OUT)
    print('Notícias:', ', '.join(f'{key}={value}' for key, value in counts.items()))
    print('Câmbio:', payload['exchange'])


if __name__ == '__main__':
    main()
