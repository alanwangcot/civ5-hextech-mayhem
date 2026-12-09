"""Read the card definitions used by text, art and gameplay generation."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIERS = ('S', 'G', 'P')
# Published review IDs remain stable when a proposal changes tier.
RETIRED = {'G87','G107','G109','G118'}
# Cards that changed tier show a code of their new tier. The card ID still follows the review code, so saves keep working.
RECODED = {'S106':'G130','P109':'G131','P110':'G132','P130':'G133','P132':'G129',
           'G101':'S121','G104':'S122','G103':'P139','G120':'P140',
           # A later addition whose review code a recoded card already shows takes the next free code.
           'G129':'G134','P139':'P141','P140':'P142','S121':'S123'}


def read(name):
    return json.loads((HERE / (name+'.json')).read_text(encoding='utf8'))

def read_proposals():
    proposals = []
    next_num = {'S':61,'G':62,'P':61}
    def add(t,en,zh,ent,zht,mask,origin,civ='',gate='',note=''):
        review=t+str(next_num[t])
        next_num[t]+=1
        assert all((en,zh,ent,zht)) and 0<mask<=255
        if review=='G126':
            gate='僅限單人'
        code=RECODED.get(review,review)
        proposals.append(dict(code=code,review=review,id={'S':200,'G':400,'P':600}[review[0]]+int(review[1:]),
                              t=code[0],en=en,zh=zh,ent=ent,zht=zht,
                              mask=0 if code in RETIRED else mask,origin=origin,civ=civ,gate=gate,note=note))

    for t,civ,en,zh,mask,ent,zht,note in read('civilizations'):
        add(t,en,zh,ent,zht,mask,'文明专属',civ=civ,note=note)
    for t,en,zh,mask,theme,ent,zht,gate,note in read('concepts'):
        add(t,en,zh,ent,zht,mask,'附件通用',gate=gate,note=note)
    for t,name in zip(TIERS,['silver','gold','prismatic']):
        for en,zh,ent,zht,mask in read(name):
            add(t,en,zh,ent,zht,mask,'原创通用')
    for code,art,en,zh,ent,zht,mask in read('additions'):
        add(code[0],en,zh,ent,zht,mask,'原创通用')
        assert proposals[-1]['code']==code
        proposals[-1]['art']=art
    assert len({p['code'] for p in proposals})==len(proposals) and len({p['id'] for p in proposals})==len(proposals)
    return proposals
