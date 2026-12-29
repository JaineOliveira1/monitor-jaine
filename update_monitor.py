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
MAX_PER_DOMAIN_PER_SECTION = 2
COLLECTION_STATS = {'queries_total': 0, 'queries_ok': 0, 'queries_failed': 0, 'failed_queries': []}

QUERIES = {
    'turismo': [
        'turismo Brasil ecoturismo turismo de natureza parques reservas naturais',
        'notícias turismo Brasil hotelaria hospedagem ocupação hoteleira viagens',
        'mercado de turismo Brasil destinos experiências turismo sustentável',
        'turismo de aventura parques nacionais trilhas observação de aves Brasil',
        'Embratur turismo internacional Brasil dados visitantes destinos 2026',
        'ABETA turismo de aventura ecoturismo Brasil parques natureza',
        'site:embratur.com.br turismo ecoturismo notícias',
        'site:gov.br/turismo notícias turismo Brasil',
    ],
    'vale_ribeira': [
        'Vale do Ribeira notícias desenvolvimento regional municípios Registro SP',
        'turismo Vale do Ribeira Iguape Cananéia Eldorado Iporanga Apiaí',
        'Registro SP notícias economia infraestrutura cultura Vale do Ribeira',
        'Pariquera-Açu Jacupiranga Cajati Juquiá Miracatu Sete Barras notícias',
        'Vale do Ribeira agricultura familiar comunidades tradicionais quilombolas notícias',
        'conservação ambiental Mata Atlântica Vale do Ribeira políticas públicas pesquisa',
        'site:semil.sp.gov.br Vale do Ribeira meio ambiente',
    ],
    'mata': [
        'Mata Atlântica notícias conservação biodiversidade restauração florestal Brasil',
        'Lei da Mata Atlântica desmatamento recuperação vegetação nativa 2026',
        'Fundação SOS Mata Atlântica dados desmatamento restauração monitoramento',
        'reflorestamento restauração ecológica espécies nativas corredores ecológicos Brasil',
        'unidades de conservação RPPN parques Mata Atlântica pesquisa biodiversidade',
        'viveiros sementes nativas restauração florestal pagamento serviços ambientais',
        'site:sosma.org.br Mata Atlântica desmatamento restauração',
        'site:semil.sp.gov.br Mata Atlântica conservação',
    ],
    'carbono': [
        'mercado de carbono Brasil créditos carbono SBCE regulamentação 2026',
        'Sistema Brasileiro de Comércio de Emissões SBCE mercado regulado notícias',
        'créditos de carbono mercado voluntário Brasil projetos certificação integridade',
        'carbono florestal soluções baseadas na natureza Brasil empresas notícias',
        'descarbonização indústria Brasil emissões ESG transição energética 2026',
        'mercado carbono CORSIA CBAM sustentabilidade finanças verdes empresas Brasil',
        'site:gov.br/fazenda mercado de carbono SBCE',
        'site:gov.br/mma carbono restauração florestal',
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



def source_domain(row):
    """Identifica o domínio do veículo; usa o nome da fonte se o link não foi resolvido."""
    url = row.get('url') or row.get('url_google') or ''
    try:
        host = urllib.parse.urlsplit(url).hostname or ''
        if host and not host.endswith('google.com'):
            return host.lower().removeprefix('www.')
    except Exception:
        pass
    return normalize_title(row.get('fonte', 'fonte desconhecida')) or 'fonte desconhecida'


def impact_label(title, description=''):
    text = normalize_title(title + ' ' + description)
    groups = [
        ('Regulatório', ['lei ', 'decreto', 'portaria', 'regulamentacao', 'norma', 'sbce']),
        ('Mercado', ['investimento', 'faturamento', 'mercado', 'empresa', 'fusao', 'aquisicao', 'resultado']),
        ('Turismo', ['turismo', 'hotel', 'hospedagem', 'destino', 'viajante', 'ecoturismo']),
        ('Ambiental', ['mata atlantica', 'biodiversidade', 'conservacao', 'restauracao', 'desmatamento', 'floresta']),
        ('Oportunidade', ['edital', 'inscricao', 'premio', 'evento', 'congresso', 'chamada publica', 'parceria']),
    ]
    for label, terms in groups:
        if any(term in text for term in terms):
            return label
    return 'Contexto'


def relevance_score(row, section):
    """Pontua atualidade, aderência temática e confiabilidade editorial básica."""
    title = normalize_title(row.get('titulo', ''))
    desc = normalize_title(row.get('resumo', ''))
    text = title + ' ' + desc
    keywords = {
        'turismo': ['turismo', 'ecoturismo', 'hotelaria', 'destino', 'hospedagem', 'viagem', 'parque'],
        'vale_ribeira': ['vale do ribeira', 'registro', 'iguape', 'cananeia', 'eldorado', 'apiai', 'iporanga', 'cajati'],
        'mata': ['mata atlantica', 'biodiversidade', 'restauracao', 'floresta', 'desmatamento', 'conservacao'],
        'carbono': ['carbono', 'emissoes', 'descarbonizacao', 'sbce', 'credito', 'esg'],
        'eventos': ['evento', 'congresso', 'feira', 'seminario', 'encontro', 'festival', 'inscricao'],
    }.get(section, [])
    score = sum(2 for word in keywords if word in text)
    # Pequeno bônus para fontes institucionais/primárias reconhecíveis.
    domain = source_domain(row)
    if any(token in domain for token in ('gov.br', 'embratur', 'semil.sp.gov.br', 'sosma.org.br', 'abeta')):
        score += 3
    return score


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
        COLLECTION_STATS['queries_total'] += 1
        try:
            root_xml = ET.fromstring(get_bytes(rss))
            COLLECTION_STATS['queries_ok'] += 1
            for item in root_xml.findall('./channel/item'):
                title = clean(item.findtext('title'))
                link = (item.findtext('link') or '').strip()
                source = clean(item.findtext('source')) or 'Fonte não identificada'
                desc = clean(item.findtext('description'))
                pub = item.findtext('pubDate')
                if not title or not link:
                    continue
                if company:
                    # Evita matérias em que a empresa aparece apenas por coincidência.
                    terms = re.findall(r'"([^"]+)"', query) or [company]
                    searchable = normalize_title(title + ' ' + desc)
                    if not any((normalize_title(term) in searchable) or any(token in searchable.split() for token in normalize_title(term).split() if len(token) >= 3) for term in terms):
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
            COLLECTION_STATS['queries_failed'] += 1
            COLLECTION_STATS['failed_queries'].append(f'{section}: {query[:90]}')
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

    # Mantém link de pesquisa do Google News quando o link editorial não pôde ser resolvido.
    for item in all_items:
        if not item.get('url') and item.get('url_google'):
            item['url'] = item['url_google']
            item['url_tipo'] = 'google_news_fallback'
        else:
            item['url_tipo'] = 'original'
        item['impacto'] = impact_label(item.get('titulo', ''), item.get('resumo', ''))

    # Segunda deduplicação: relevância + atualidade + diversidade de veículos.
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
    global COLLECTION_STATS
    COLLECTION_STATS = {'queries_total': 0, 'queries_ok': 0, 'queries_failed': 0, 'failed_queries': []}
    previous = {}
    if OUT.exists():
        try:
            previous = json.loads(OUT.read_text(encoding='utf-8'))
        except Exception as exc:
            print(f'Não foi possível ler o JSON anterior; ele será preservado se a coleta falhar: {exc}')

    news = fetch_news()
    tracked_sections = ['turismo', 'vale_ribeira', 'mata', 'carbono', 'eventos']
    fresh_counts = {section: len(news.get(section, [])) for section in tracked_sections}
    if not any(fresh_counts.values()) and not news.get('votorantim'):
        raise RuntimeError('Nenhuma notícia válida foi coletada. O data.json anterior foi preservado.')

    stale_sections = []
    previous_news = previous.get('news', {}) if isinstance(previous, dict) else {}
    section_generated_at = dict(previous.get('section_generated_at', {})) if isinstance(previous, dict) else {}
    for section in tracked_sections:
        if news.get(section):
            section_generated_at[section] = datetime.now(TZ).isoformat(timespec='seconds')
        elif previous_news.get(section):
            news[section] = previous_news[section]
            stale_sections.append(section)
    if not news.get('votorantim') and previous_news.get('votorantim'):
        news['votorantim'] = previous_news['votorantim']
        stale_sections.append('votorantim')
    elif news.get('votorantim'):
        section_generated_at['votorantim'] = datetime.now(TZ).isoformat(timespec='seconds')

    exchange = [fetch_rate('USD'), fetch_rate('EUR')]
    now = datetime.now(TZ)
    counts = {section: len(news.get(section, [])) for section in tracked_sections}
    below_minimum = [section for section, count in counts.items() if count < MIN_NEWS_PER_SECTION]
    notice = (
        'Fontes: Google News RSS, incluindo buscas direcionadas a domínios institucionais (Embratur, Ministério do Turismo, SEMIL, SOS Mata Atlântica, Fazenda e MMA). '
        'Essas buscas ampliam a cobertura, mas não substituem feeds RSS próprios ainda não confirmados. '
        'Meta de 4 a 6 notícias distintas por tema; prioriza atualidade e aderência temática, com limite preferencial de duas notícias por domínio em cada seção. '
        'A busca editorial prioriza 30 dias e amplia até 60 dias quando necessário. Eventos: publicações dos últimos 365 dias, somente com data futura explícita. '
        'Votorantim: até duas notícias por empresa/entidade em 30 dias, com validação do nome no título ou descrição. '
        'Links originais são priorizados; quando a resolução falha, o link do Google News é mantido como alternativa. '
        'A meta depende da disponibilidade de notícias relevantes; o sistema não cria itens artificiais. '
        'Câmbio: referência do Banco Central Europeu via Frankfurter, não cotação comercial em tempo real.'
    )
    if stale_sections:
        notice += ' Seções sem novos resultados nesta coleta mantêm temporariamente a última versão válida: ' + ', '.join(stale_sections) + '.'
    if below_minimum:
        notice += ' Seções abaixo da meta de quatro notícias: ' + ', '.join(below_minimum) + '.'

    payload = {
        'generated_at': now.isoformat(timespec='seconds'),
        'generated_label': now.strftime('%d/%m/%Y às %H:%M'),
        'timezone': 'America/Sao_Paulo',
        'news': news,
        'exchange': exchange,
        'notice': notice,
        'news_counts': counts,
        'fresh_news_counts': fresh_counts,
        'stale_sections': stale_sections,
        'section_generated_at': section_generated_at,
        'collection_stats': {
            'queries_total': COLLECTION_STATS['queries_total'],
            'queries_ok': COLLECTION_STATS['queries_ok'],
            'queries_failed': COLLECTION_STATS['queries_failed'],
            'failed_queries': COLLECTION_STATS['failed_queries'][:20],
        },
    }
    # Escrita atômica: o arquivo anterior só é substituído depois de JSON completo.
    temp_out = OUT.with_suffix('.json.tmp')
    temp_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    json.loads(temp_out.read_text(encoding='utf-8'))  # valida antes de substituir
    temp_out.replace(OUT)
    print('Arquivo atualizado:', OUT)
    print('Notícias novas:', ', '.join(f'{key}={value}' for key, value in fresh_counts.items()))
    print('Consultas RSS:', f"{COLLECTION_STATS['queries_ok']}/{COLLECTION_STATS['queries_total']} bem-sucedidas; {COLLECTION_STATS['queries_failed']} falhas")
    if stale_sections:
        print('Seções preservadas da coleta anterior:', ', '.join(stale_sections))
    print('Câmbio:', payload['exchange'])


if __name__ == '__main__':
    main()
