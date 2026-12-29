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
        'Grupo Votorantim Votorantim S.A. negócios investimentos resultados empresas',
        'Votorantim Cimentos Nexa Auren CBA negócios aquisições resultados',
        'Votorantim notícias estratégia governança sustentabilidade inovação',
    ],
    'radar': [
        'Brasil economia negócios empresas investimentos indústria infraestrutura energia inovação',
        'mercado brasileiro empresas fusões aquisições resultados negócios sustentabilidade',
        'turismo economia tecnologia inteligência artificial negócios Brasil',
    ],
}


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
    cutoff = now - timedelta(days=35)
    result = {key: [] for key in QUERIES}
    for section, queries in QUERIES.items():
        seen = set()
        for query in queries:
            rss = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({
                'q': query + ' when:35d', 'hl': 'pt-BR', 'gl': 'BR', 'ceid': 'BR:pt-419'
            })
            try:
                root = ET.fromstring(get_bytes(rss))
                for item in root.findall('./channel/item'):
                    title = clean(item.findtext('title'))
                    link = (item.findtext('link') or '').strip()
                    source = clean(item.findtext('source')) or 'Fonte não identificada'
                    desc = clean(item.findtext('description'))
                    pub = item.findtext('pubDate')
                    if not title or not link or title.casefold() in seen:
                        continue
                    try:
                        dt = parsedate_to_datetime(pub).astimezone(timezone.utc) if pub else now
                    except Exception:
                        dt = now
                    if dt < cutoff:
                        continue
                    seen.add(title.casefold())
                    result[section].append({
                        'titulo': title,
                        'resumo': desc[:420],
                        'fonte': source,
                        'data': dt.astimezone(TZ).strftime('%d/%m/%Y'),
                        'url_google': link,
                        'url': None,
                        '_ts': dt.timestamp(),
                    })
            except Exception as exc:
                print(f'RSS falhou ({section} / {query}): {exc}')
        result[section].sort(key=lambda row: row['_ts'], reverse=True)
        result[section] = result[section][:7]

    # Resolve os links Google News para os endereços originais dos veículos.
    all_items = [item for items in result.values() for item in items]
    google_links = [item['url_google'] for item in all_items]
    try:
        from googlenewsdecoder import gnewsdecoder
        if google_links:
            decoded = gnewsdecoder(google_links, interval=0.25, timeout=18)
            if isinstance(decoded, dict):
                decoded = [decoded]
            for item, answer in zip(all_items, decoded or []):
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
        'notice': 'Notícias: Google News RSS, com links originais resolvidos quando disponíveis. Câmbio: referência do Banco Central Europeu via Frankfurter; pode não refletir a cotação comercial em tempo real.',
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Arquivo atualizado:', OUT)
    print('Notícias:', ', '.join(f'{key}={len(value)}' for key, value in payload['news'].items()))
    print('Câmbio:', payload['exchange'])


if __name__ == '__main__':
    main()
