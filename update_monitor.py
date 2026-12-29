#!/usr/bin/env python3
"""Atualiza notícias, câmbio e frase do dia para o Monitor Jaíne."""
import json
import re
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
        'turismo Vale do Ribeira turismo de aventura parques reservas naturais',
    ],
    'mata': [
        'Mata Atlântica restauração florestal Vale do Ribeira conservação biodiversidade',
        'viveiros mudas nativas reflorestamento corredores ecológicos conservação ambiental',
        'pagamento por serviços ambientais restauração florestal comunidades tradicionais São Paulo',
    ],
    'carbono': [
        'créditos de carbono Brasil mercado regulado mercado voluntário empresas',
        'mercado de carbono Brasil restauração florestal soluções baseadas na natureza',
        'descarbonização sustentabilidade ESG biodiversidade empresas Brasil',
    ],
    'votorantim': [
        'Votorantim S.A. estratégia investimentos resultados governança',
        'Grupo Votorantim empresas negócios aquisições resultados sustentabilidade',
    ],
    'vale_ribeira': [
        'Vale do Ribeira notícias região municípios desenvolvimento regional',
        'Vale do Ribeira turismo cultura agricultura comunidades tradicionais',
        'Vale do Ribeira meio ambiente conservação infraestrutura políticas públicas',
    ],
    'eventos': [
        'próximos eventos Brasil turismo sustentabilidade meio ambiente negócios feira congresso 2027',
        'agenda eventos futuros Vale do Ribeira turismo cultura festival feira',
        'inscrições abertas congresso encontro seminário turismo ecoturismo conservação ambiental Brasil',
    ],
    'radar': [
        'Brasil economia negócios empresas investimentos indústria infraestrutura energia inovação',
        'mercado brasileiro empresas fusões aquisições resultados negócios sustentabilidade',
        'turismo economia tecnologia inteligência artificial negócios Brasil',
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


def fetch_news():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=NEWS_DAYS) if NEWS_DAYS > 0 else None
    result = {key: [] for key in QUERIES}
    # Consultas editoriais gerais mantidas nas demais seções.
    jobs = []
    for section, queries in QUERIES.items():
        for query in queries:
            jobs.append((section, query, None))
    # Uma ou mais consultas específicas para CADA empresa/entidade do grupo.
    for company, company_queries in VOTORANTIM_ENTITIES:
        for query in company_queries:
            jobs.append(('votorantim', query, company))

    # Deduplicação por título normalizado; quando uma notícia aparece em mais de
    # uma busca, todos os nomes de empresas associados são preservados.
    seen = {key: {} for key in result}
    for section, query, company in jobs:
        rss = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({
            'q': (f'{query} when:{NEWS_DAYS}d' if NEWS_DAYS > 0 else query), 'hl': 'pt-BR', 'gl': 'BR', 'ceid': 'BR:pt-419'
        })
        try:
            root = ET.fromstring(get_bytes(rss))
            for item in root.findall('./channel/item'):
                title = clean(item.findtext('title'))
                link = (item.findtext('link') or '').strip()
                source = clean(item.findtext('source')) or 'Fonte não identificada'
                desc = clean(item.findtext('description'))
                pub = item.findtext('pubDate')
                if not title or not link:
                    continue
                try:
                    dt = parsedate_to_datetime(pub).astimezone(timezone.utc) if pub else now
                except Exception:
                    dt = now
                if cutoff and dt < cutoff:
                    continue
                key = re.sub(r'[^a-z0-9]+', ' ', title.casefold()).strip()
                if key in seen[section]:
                    existing = seen[section][key]
                    if company and company not in existing['_empresas']:
                        existing['_empresas'].append(company)
                    continue
                row = {
                    'titulo': title,
                    'resumo': desc[:420],
                    'fonte': source,
                    'data': dt.astimezone(TZ).strftime('%d/%m/%Y'),
                    'url_google': link,
                    'url': None,
                    'categoria': company or ('Grupo Votorantim' if section == 'votorantim' else 'Notícia'),
                    '_empresas': [company] if company else [],
                    '_ts': dt.timestamp(),
                }
                seen[section][key] = row
        except Exception as exc:
            print(f'RSS falhou ({section} / {query}): {exc}')

    # Remove notícias repetidas entre temas. A primeira seção da ordem abaixo
    # mantém a notícia; as demais recebem apenas matérias ainda não exibidas.
    section_priority = ['turismo', 'mata', 'carbono', 'votorantim', 'vale_ribeira', 'eventos', 'radar']
    globally_seen = set()
    for section in section_priority:
        for key in list(seen[section].keys()):
            row = seen[section][key]
            url_key = (row.get('url_google') or '').split('&')[0].rstrip('/')
            dedupe_key = key or url_key
            if dedupe_key in globally_seen or (url_key and url_key in globally_seen):
                del seen[section][key]
                continue
            globally_seen.add(dedupe_key)
            if url_key:
                globally_seen.add(url_key)

    for section in result:
        rows = list(seen[section].values())
        for row in rows:
            if row['_empresas']:
                row['empresa'] = ', '.join(row['_empresas'])
                row['categoria'] = row['empresa']
            row.pop('_empresas', None)
        rows.sort(key=lambda row: row['_ts'], reverse=True)
        result[section] = rows

    # Resolve os links em lotes para não depender de uma única chamada muito grande.
    all_items = [item for items in result.values() for item in items]
    google_links = [item['url_google'] for item in all_items]
    try:
        from googlenewsdecoder import gnewsdecoder
        for offset in range(0, len(google_links), 40):
            batch_links = google_links[offset:offset + 40]
            decoded = gnewsdecoder(batch_links, interval=0.25, timeout=18)
            if isinstance(decoded, dict):
                decoded = [decoded]
            for item, answer in zip(all_items[offset:offset + 40], decoded or []):
                if answer and answer.get('success'):
                    candidate = answer.get('decoded_url')
                    if isinstance(candidate, str) and candidate.startswith('https://'):
                        item['url'] = candidate
    except Exception as exc:
        print(f'Não foi possível resolver alguns links do Google News: {exc}')

    for items in result.values():
        for item in items:
            item.pop('_ts', None)
            item.pop('url_google', None)
    print(f'Entidades monitoradas na seção Votorantim: {len(VOTORANTIM_ENTITIES)}')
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
        'notice': f'Notícias: Google News RSS. São exibidas até seis notícias por tema, sem repetição de títulos entre seções. A seção Grupo Votorantim pesquisa individualmente {len(VOTORANTIM_ENTITIES)} empresas, subsidiárias, coligadas, joint ventures e fundos citados no levantamento, sem filtro temporal explícito. A coleta depende dos resultados indexados e dos limites do RSS; não representa garantia de cobertura de toda notícia publicada na internet. Próximos eventos são encontrados por consultas de agenda e devem ser confirmados na fonte original. Links originais são resolvidos quando disponíveis. Câmbio: referência do Banco Central Europeu via Frankfurter; pode não refletir a cotação comercial em tempo real.',
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Arquivo atualizado:', OUT)
    print('Notícias:', ', '.join(f'{key}={len(value)}' for key, value in payload['news'].items()))
    print('Câmbio:', payload['exchange'])


if __name__ == '__main__':
    main()
