#!/usr/bin/env python3
"""Atualiza notícias, câmbio e frase do dia para o Monitor Jaíne."""
import difflib
import json
import re
import unicodedata
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'data.json'
TZ = ZoneInfo('America/Sao_Paulo')
UA = 'Mozilla/5.0 (compatible; MonitorJaine/2.0; +https://github.com/)'

NEWS_DAYS = 0  # 0 = sem filtro temporal explícito; o RSS ainda tem limites próprios

QUERIES = {
    'turismo': [
        'turismo ecoturismo Brasil turismo de natureza hotelaria experiências hospedagem',
        'turismo sustentável Brasil eventos viagens hotelaria inovação atendimento',
        'turismo de aventura parques reservas naturais destinos Brasil',
    ],
    'vale_ribeira': [
        'Vale do Ribeira notícias região municípios desenvolvimento regional',
        'Vale do Ribeira turismo cultura agricultura comunidades tradicionais',
        'Vale do Ribeira meio ambiente conservação infraestrutura políticas públicas',
    ],
    'mata': [
        'Mata Atlântica restauração florestal conservação biodiversidade Brasil',
        'viveiros mudas nativas reflorestamento corredores ecológicos conservação ambiental',
        'pagamento por serviços ambientais restauração florestal Mata Atlântica',
    ],
    'carbono': [
        'créditos de carbono Brasil mercado regulado mercado voluntário empresas',
        'mercado de carbono Brasil restauração florestal soluções baseadas na natureza',
        'descarbonização sustentabilidade ESG biodiversidade empresas Brasil',
    ],
    'eventos': [
        'agenda próximos eventos 2027 turismo sustentabilidade meio ambiente negócios feira congresso Brasil',
        'agenda eventos futuros Vale do Ribeira turismo cultura festival feira 2027',
        'inscrições abertas congresso encontro seminário turismo ecoturismo conservação ambiental Brasil 2027',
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
    """Compara URLs e títulos, filtrando comparações aproximadas desnecessárias."""
    title = normalize_title(news.get('titulo', ''))
    url = canonical_url(news.get('url') or news.get('url_google'))

    if not title and not url:
        return False

    palavras_ignorar = {
        'a', 'o', 'as', 'os', 'de', 'do', 'da', 'dos', 'das',
        'em', 'no', 'na', 'nos', 'nas', 'um', 'uma', 'e'
    }

    tokens = [p for p in title.split() if p not in palavras_ignorar]
    ancora = tokens[0] if tokens else ''

    for previous in existing:
        previous_url = canonical_url(
            previous.get('url') or previous.get('url_google')
        )

        if url and previous_url and url == previous_url:
            return True

        previous_title = normalize_title(previous.get('titulo', ''))

        if not title or not previous_title:
            continue

        if title == previous_title:
            return True

        previous_tokens = [
            p for p in previous_title.split()
            if p not in palavras_ignorar
        ]

        if not previous_tokens or ancora != previous_tokens[0]:
            continue

        maior = max(len(title), len(previous_title))
        menor = min(len(title), len(previous_title))

        if maior and menor / maior < 0.80:
            continue

        comparador = difflib.SequenceMatcher(
            None, title, previous_title, autojunk=False
        )

        if comparador.quick_ratio() >= threshold:
            if comparador.ratio() >= threshold:
                return True

    return False


class PhraseParser(HTMLParser):
    """Captura a primeira frase exibida após o texto introdutório do site."""
    def __init__(self):
        super().__init__()
        self.started = False
        self.anchor_active = False
        self.h5_active = False
        self.anchor_text = []
        self.h5_text = []
        self.quotes = []
        self.authors = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a' and self.started:
            self.anchor_active = True
            self.anchor_text = []
        if tag == 'h5' and self.started:
            self.h5_active = True
            self.h5_text = []

    def handle_endtag(self, tag):
        if tag == 'a' and self.anchor_active:
            value = clean(''.join(self.anchor_text)).strip('"“” ')
            if value:
                self.quotes.append(value)
            self.anchor_active = False
        if tag == 'h5' and self.h5_active:
            value = clean(''.join(self.h5_text)).strip('() ')
            if value:
                self.authors.append(value)
            self.h5_active = False

    def handle_data(self, data):
        if 'Diariamente uma frase de grandes pensadores' in data:
            self.started = True
        if self.anchor_active:
            self.anchor_text.append(data)
        if self.h5_active:
            self.h5_text.append(data)


def fetch_daily_phrase():
    try:
        html = get_bytes('https://frasedodia.net/', timeout=20).decode('utf-8', 'replace')
        parser = PhraseParser()
        parser.feed(html)
        phrase = next((q for q in parser.quotes if len(q.split()) >= 4), '')
        author = parser.authors[0] if parser.authors else 'Frase do Dia'
        if not phrase:
            raise ValueError('A frase não foi localizada na página.')
        # Limita a citação a 24 palavras e mantém o crédito ao autor/site.
        words = phrase.split()
        if len(words) > 24:
            phrase = ' '.join(words[:24]).rstrip(' ,;:') + '…'
        return {'texto': phrase, 'autor': author, 'fonte': 'Frase do Dia', 'url': 'https://frasedodia.net/'}
    except Exception as exc:
        print(f'Frase do dia indisponível: {exc}')
        return {'texto': None, 'autor': None, 'fonte': 'Frase do Dia', 'url': 'https://frasedodia.net/'}


def parse_event_date(text, today):
    """Retorna uma data de evento explícita no texto, se houver."""
    months = {'janeiro':1,'fevereiro':2,'março':3,'marco':3,'abril':4,'maio':5,'junho':6,
              'julho':7,'agosto':8,'setembro':9,'outubro':10,'novembro':11,'dezembro':12}
    candidates = []
    for m in re.finditer(r'\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b', text):
        try: candidates.append(datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date())
        except ValueError: pass
    for m in re.finditer(r'\b(20\d{2})-(\d{1,2})-(\d{1,2})\b', text):
        try: candidates.append(datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date())
        except ValueError: pass
    for m in re.finditer(r'\b(\d{1,2})\s+de\s+([a-zç]+)(?:\s+de\s+(20\d{2}))?\b', text.casefold()):
        month = months.get(m.group(2))
        if month:
            year = int(m.group(3)) if m.group(3) else today.year
            try:
                d = datetime(year, month, int(m.group(1))).date()
                if not m.group(3) and d < today:
                    d = d.replace(year=year+1)
                candidates.append(d)
            except ValueError: pass
    future = [d for d in candidates if d >= today]
    return min(future) if future else None


def fetch_news():
    now = datetime.now(timezone.utc)
    today_local = datetime.now(TZ).date()
    cutoff_30d = now - timedelta(days=30)
    result = {key: [] for key in QUERIES}
    company_seen = {company: {} for company, _ in VOTORANTIM_ENTITIES}
    jobs = []
    for section, queries in QUERIES.items():
        for query in queries:
            jobs.append((section, query, None))
    for company, company_queries in VOTORANTIM_ENTITIES:
        for query in company_queries:
            jobs.append(('votorantim', query, company))

    seen = {key: {} for key in QUERIES}
    for section, query, company in jobs:
        query_text = f'{query} when:30d' if company else query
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
                try: dt = parsedate_to_datetime(pub).astimezone(timezone.utc) if pub else now
                except Exception: dt = now
                if company and dt < cutoff_30d:
                    continue
                event_date = None
                if section == 'eventos':
                    event_date = parse_event_date(title + ' ' + desc, today_local)
                    if event_date is None:
                        continue
                key = re.sub(r'[^a-z0-9]+', ' ', title.casefold()).strip()
                target = company_seen[company] if company else seen[section]
                if key in target:
                    continue
                row = {
                    'titulo': title, 'resumo': desc[:420], 'fonte': source,
                    'data': dt.astimezone(TZ).strftime('%d/%m/%Y'),
                    'url_google': link, 'url': None,
                    'categoria': company or 'Notícia', '_ts': dt.timestamp(),
                }
                if event_date:
                    row['data_evento'] = event_date.strftime('%d/%m/%Y')
                target[key] = row
        except Exception as exc:
            print(f'RSS falhou ({section} / {query}): {exc}')

    # Deduplicação inicial entre temas, antes de resolver os links originais.
    # A ordem define qual seção mantém a notícia quando houver conflito.
    priority = ['turismo', 'vale_ribeira', 'mata', 'carbono', 'eventos']
    globally_seen = []
    for section in priority:
        unique_rows = []
        rows = sorted(seen[section].values(), key=lambda row: row['_ts'], reverse=True)
        for row in rows:
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
        result[section] = unique_rows[:18]

    grouped_companies = []
    for company, _ in VOTORANTIM_ENTITIES:
        rows = sorted(company_seen[company].values(), key=lambda row: row['_ts'], reverse=True)
        unique_rows = []
        for row in rows:
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
            if len(unique_rows) == 8:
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
            if isinstance(decoded, dict): decoded = [decoded]
            for item, answer in zip(all_items[offset:offset + 40], decoded or []):
                if answer and answer.get('success'):
                    candidate = answer.get('decoded_url')
                    if isinstance(candidate, str) and candidate.startswith('https://'):
                        item['url'] = candidate
    except Exception as exc:
        print(f'Não foi possível resolver alguns links do Google News: {exc}')

    # Segunda deduplicação: agora os links originais já foram resolvidos.
    # Isso identifica a mesma matéria mesmo quando o RSS usa URLs Google diferentes.
    globally_seen = []
    for section in priority:
        unique_rows = []
        rows = sorted(result[section], key=lambda row: row['_ts'], reverse=True)
        for row in rows:
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
        result[section] = unique_rows[:6]

    filtered_groups = []
    for group in result['votorantim']:
        unique_rows = []
        for row in sorted(group['noticias'], key=lambda item: item['_ts'], reverse=True):
            if is_duplicate_news(row, globally_seen):
                continue
            globally_seen.append(row)
            unique_rows.append(row)
            if len(unique_rows) == 3:
                break
        if unique_rows:
            filtered_groups.append({'empresa': group['empresa'], 'noticias': unique_rows})
    result['votorantim'] = filtered_groups
    grouped_companies = filtered_groups
    all_items = [item for section in priority for item in result[section]]
    all_items += [item for group in grouped_companies for item in group['noticias']]

    for item in all_items:
        item.pop('_ts', None)
        item.pop('url_google', None)
        item.pop('resumo', None)
    print(f'Empresas/entidades com notícias recentes na seção Votorantim: {len(grouped_companies)}')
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
    now = datetime.now(TZ)
    payload = {
        'generated_at': now.isoformat(timespec='seconds'),
        'generated_label': now.strftime('%d/%m/%Y às %H:%M'),
        'timezone': 'America/Sao_Paulo',
        'news': fetch_news(),
        'exchange': [fetch_rate('USD'), fetch_rate('EUR')],
        'daily_phrase': fetch_daily_phrase(),
        'notice': f'Notícias: Google News RSS. São exibidas até seis notícias por tema, sem repetição de manchetes entre seções. Votorantim: subseções por empresa/entidade, até três notícias publicadas nos últimos 30 dias; empresas sem resultados nesse período são omitidas. Próximos eventos: somente itens com data futura explícita, a partir de hoje; confirme detalhes e inscrições na fonte original. A coleta depende dos resultados indexados e dos limites do RSS, sem garantia de cobertura integral da internet. Links originais são resolvidos quando disponíveis. Câmbio: referência do Banco Central Europeu via Frankfurter; pode não refletir a cotação comercial em tempo real.',
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Arquivo atualizado:', OUT)
    print('Notícias:', ', '.join(f'{key}={len(value)}' for key, value in payload['news'].items()))
    print('Câmbio:', payload['exchange'])


if __name__ == '__main__':
    main()
