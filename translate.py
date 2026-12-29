from pathlib import Path
from xml.etree import ElementTree
from html import escape

def localize():
    labels={
    '01  /  GITHUB ACTIVITY':'01  /  ATIVIDADE NO GITHUB',
    '02  /  CONTRIBUTION MAP':'02  /  MAPA DE CONTRIBUIÇÕES',
    'Contributions':'Contribuições','Streak · days':'Dias seguidos','Best · days':'Recorde · dias',
    'Monthly contributions':'Contribuições por mês','Last 12 months':'Últimos 12 meses',
    'All-time commits':'Total de commits','Lines added':'Linhas adicionadas','Lines removed':'Linhas removidas',
    'Private / public':'Privados / públicos','Primary language':'Linguagem principal','Share of code by size':'Volume de código',
    'Bytes across non-fork projects':'Bytes nos projetos sem forks',
    'Other':'Outras','Commits by hour  /  São Paulo':'Commits por hora  /  São Paulo','Commits by weekday':'Commits por dia da semana',
    'Mo':'Seg','Tu':'Ter','We':'Qua','Th':'Qui','Fr':'Sex','Sa':'Sáb','Su':'Dom','52 weeks':'52 semanas','7+ contributions':'7+ contribuições'}
    months=dict(zip('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(),'Jan Fev Mar Abr Mai Jun Jul Ago Set Out Nov Dez'.split()))
    import re
    def pt(match):
        value=match.group(1)
        s=labels.get(value,value).replace('classified repositories','repositórios classificados')
        if re.fullmatch(r'(?:\d{2} )?[A-Z][a-z]{2}(?: \d{4})?',s):
            s=' '.join(months.get(word,word) for word in s.split())
        if re.fullmatch(r'[0-9,]+',s):s=s.replace(',','.')
        if s.endswith('%'):s=s.replace('.',',')
        return '>'+s+'</text>'
    for name in ['activity','trail']:
        original=Path(name+'.svg').read_text(encoding='utf8')
        output=re.sub(r'>([^<>]+)</text>',pt,original)
        ElementTree.fromstring(output)
        Path(name+'-pt.svg').write_text(output,encoding='utf8')

if __name__=='__main__': localize()
