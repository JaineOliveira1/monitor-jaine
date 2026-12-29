#!/usr/bin/env python3
"""Atualiza notícias via RSS do Google News e cotações via Yahoo Finance chart API."""
import json, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'data.json'
UA = 'Mozilla/5.0 (compatible; MonitorJaine/1.0)'

QUERIES = {
    'turismo': [
        'turismo ecoturismo Brasil hotelaria turismo de natureza',
        'turismo sustentável Brasil eventos hotelaria inteligência artificial',
    ],
    'mata': [
        'Mata Atlântica restauração florestal Vale do Ribeira',
        'viveiros mudas nativas reflorestamento conservação Mata Atlântica',
    ],
    'carbono': [
        'créditos de carbono Brasil mercado regulado empresas',
        'mercado voluntário carbono Brasil restauração florestal',
    ],
    'votorantim': [
        'Votorantim S.A. negócios empresas resultados investimentos',
        'CBA Nexa Auren Hypera Motiva notícias empresas',
    ],
}
TICKERS = {
    'CBAV3': ('CBAV3.SA', 'R$'),
    'NEXA': ('NEXA', 'US$'),
    'HYPE3': ('HYPE3.SA', 'R$'),
    'AURE3': ('AURE3.SA', 'R$'),
    'MOTV3': ('MOTV3.SA', 'R$'),
}

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()

def clean(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    return re.sub(r'\s+', ' ', unescape(s)).strip()

def fetch_news():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=35)
    result = {k: [] for k in QUERIES}
    seen = set()
    for section, queries in QUERIES.items():
        for query in queries:
            rss = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({
                'q': query + ' when:35d', 'hl': 'pt-BR', 'gl': 'BR', 'ceid': 'BR:pt-419'
            })
            try:
                root = ET.fromstring(get(rss))
                for item in root.findall('./channel/item'):
                    title = clean(item.findtext('title'))
                    link = (item.findtext('link') or '').strip()
                    source = clean(item.findtext('source')) or 'Google News'
                    desc = clean(item.findtext('description'))
                    pub = item.findtext('pubDate')
                    if not title or not link or link in seen:
                        continue
                    try:
                        dt = parsedate_to_datetime(pub).astimezone(timezone.utc) if pub else now
                    except Exception:
                        dt = now
                    if dt < cutoff:
                        continue
                    seen.add(link)
                    result[section].append({
                        'titulo': title, 'resumo': desc[:420], 'fonte': source,
                        'data': dt.astimezone().strftime('%d/%m/%Y'), 'url': link,
                        '_ts': dt.timestamp()
                    })
            except Exception as e:
                print(f'RSS falhou ({section} / {query}): {e}')
        result[section].sort(key=lambda x: x['_ts'], reverse=True)
        result[section] = result[section][:8]
        for item in result[section]:
            item.pop('_ts', None)
    return result

def fetch_stock(ticker, currency):
    symbol = TICKERS[ticker][0]
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range=1y&interval=1d'
    try:
        data = json.loads(get(url))['chart']['result'][0]
        timestamps = data.get('timestamp') or []
        quote = data['indicators']['quote'][0]
        closes = [x for x in (quote.get('close') or []) if x is not None]
        if not closes:
            raise ValueError('Sem preços disponíveis')
        last = closes[-1]
        previous = closes[-2] if len(closes) > 1 else None
        first = closes[0]
        var_day = ((last / previous) - 1) * 100 if previous else None
        var_year = ((last / first) - 1) * 100 if first else None
        stamp = datetime.fromtimestamp(timestamps[-1], timezone.utc).astimezone().strftime('%d/%m/%Y %H:%M') if timestamps else '—'
        return {
            'ticker': ticker,
            'preco': f'{currency} {last:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.'),
            'var_dia': f'{var_day:+.2f}%'.replace('.', ',') if var_day is not None else None,
            'var_12m': f'{var_year:+.2f}%'.replace('.', ',') if var_year is not None else None,
            'data_hora': stamp, 'fonte': 'Yahoo Finance',
            'url': f'https://finance.yahoo.com/quote/{symbol}/'
        }
    except Exception as e:
        print(f'Cotação indisponível ({ticker}): {e}')
        return {'ticker': ticker, 'preco': None, 'var_dia': None, 'var_12m': None,
                'data_hora': None, 'fonte': 'Yahoo Finance (indisponível)',
                'url': f'https://finance.yahoo.com/quote/{symbol}/'}

def main():
    now = datetime.now().astimezone()
    payload = {
        'generated_at': now.isoformat(timespec='seconds'),
        'generated_label': now.strftime('%d/%m/%Y às %H:%M'),
        'news': fetch_news(),
        'stocks': [fetch_stock(t, c) for t, (_, c) in TICKERS.items()],
        'notice': 'Notícias coletadas de feeds RSS do Google News. Cotações fornecidas pelo Yahoo Finance; podem ter atraso e não são dados em tempo real.'
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Arquivo atualizado: {OUT}; notícias: ' + ', '.join(f'{k}={len(v)}' for k,v in payload['news'].items()))

if __name__ == '__main__':
    main()
