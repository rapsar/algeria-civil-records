"""Conservative display dates from the opening of an entry's OCR text only."""
import datetime
import re
from .utils import normalize

MONTHS=['janvier','fevrier','mars','avril','mai','juin','juillet','aout','septembre','octobre','novembre','decembre']
MONTH_LABELS=['janvier','février','mars','avril','mai','juin','juillet','août','septembre','octobre','novembre','décembre']
NUMBERS={str(n):n for n in range(1,32)}
SMALL=['un','deux','trois','quatre','cinq','six','sept','huit','neuf','dix','onze','douze','treize','quatorze','quinze','seize']
NUMBERS.update({word:n for n,word in enumerate(SMALL,1)})
NUMBERS.update({'dix '+SMALL[n-11]:n for n in range(17,20)})
NUMBERS.update({'vingt':20,'trente':30,'premier':1,'1er':1})
NUMBERS.update({'vingt '+SMALL[n-21]:n for n in range(21,30)})
NUMBERS['trente un']=31


def entry_date(text):
    # Only the civic opening: later dates may describe death, birth, or witnesses.
    joined=re.sub(r'(\w)-\s*\n\s*(\w)',r'\1\2',text or '')
    opening=re.split(r'\bdevant\b',normalize(joined[:450]),maxsplit=1)[0]
    opening=re.sub(r'[‐‑–—-]',' ',opening)
    opening=re.sub(r'\s+',' ',opening)
    match=re.search(r'\ble\s+([\w &]+?)\s+('+ '|'.join(MONTHS)+r')\b',opening)
    if not match:return None
    day_words=re.sub(r'\b(?:et)\b|&',' ',match[1]);day_words=' '.join(day_words.split())
    day=NUMBERS.get(day_words)
    if day is None:return None
    month=MONTHS.index(match[2])+1
    prefix=opening[:match.start()]
    # Never fill the year from the catalogue/register when OCR omits or garbles it.
    numeric=re.search(r'\b(18\d{2}|19\d{2})\b',prefix)
    year=int(numeric[1]) if numeric else None
    written=re.search(r'\bmil(?:le)? (huit|neuf) cent\s*(.*?)\s*[,;:]?\s*$',prefix)
    if year is None and written:
        words=re.sub(r'\bet\b',' ',written[2]).strip(' ,;:')
        words=' '.join(words.split()).replace('vingts','vingt')
        values={'':0,**{k:v for k,v in NUMBERS.items() if not k.isdigit() and k not in ('premier','1er')}}
        for tens,label in [(20,'vingt'),(30,'trente'),(40,'quarante'),(50,'cinquante'),(60,'soixante')]:
            values[label]=tens
            for i,word in enumerate(SMALL[:9],1):values[label+' '+word]=tens+i
        for i in range(10,20):
            word=next(k for k,v in values.items() if v==i and not k.isdigit())
            values['soixante '+word]=60+i
        values['quatre vingt']=80
        for i in range(1,20):
            word=next(k for k,v in values.items() if v==i and not k.isdigit())
            values['quatre vingt '+word]=80+i
        if words in values:year=(1800 if written[1]=='huit' else 1900)+values[words]
    if year is None:return None
    try:iso=datetime.date(year,month,day).isoformat()
    except ValueError:return None
    return {'iso':iso,'label':f'{day} {MONTH_LABELS[month-1]} {year}',
            'date_type':'act_date','verification_status':'unverified',
            'evidence':match[0],'method':'explicit_civic_opening_in_entry_text'}
