"""Build the offline proposal and its round-by-round capacity audit from the live alpha21 catalog."""
import json
import sqlite3
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TURNS = (0, 10, 25, 40, 60, 85, 110, 130)
TIERS = ('S', 'G', 'P')
# Published review IDs remain stable when a proposal changes tier.
RETIRED = {'G87','G107','G109','G118'}
# Shipped cards that are no longer dealt keep their saved ID, rules and text with round mask 0.
# P136 From Swords to Songs was merged into P131 Battle Honours. G115 Change of Plans is held back for now.
# P125 Home Rule was removed after the 2026-12-11 audit. P150 was merged into G43.
WITHDRAWN = {'P136','G115','P125','P150'}
# Cards that changed tier show a code of their new tier. The card ID still follows the review code, so saves keep working.
RECODED = {'S106':'G130','P109':'G131','P110':'G132','P130':'G133','P132':'G129',
           'G101':'S121','G104':'S122','G103':'P139','G120':'P140',
           # A later addition whose review code a recoded card already shows takes the next free code.
           'G129':'G134','P139':'P141','P140':'P142','P141':'P143','S121':'S123','S122':'S124',
           'G86':'S125','G130':'G136','G131':'G137','S123':'S126','S124':'S127','G132':'S131','G133':'G139','G134':'G140','G135':'G141','S125':'S128','S126':'S129','G136':'G142','S127':'S130','G137':'G143',
           'P144':'G160','S133':'G161','P153':'G163','S61':'G164'}
# Exclude both successful and failed branches of these situation-dependent
# eligibility checks for a lower bound. Also omit purely religious rewards
# in the religion-off stress case, even where alpha21 still deals them.
OMIT = set("""
S07 S34 S35 S36 S37 S38 S47 S50 S51 S52 S55 S59
G35 G38 G44 G45 G46 G47 G53 G54 G57 G61
P04 P09 P31 P32 P34 P35 P36 P37 P39 P42 P44 P45 P46 P53 P55 P58 P60
""".split())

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
                              mask=0 if code in RETIRED or code in WITHDRAWN else mask,withdrawn=code in WITHDRAWN,
                              origin=origin,civ=civ,gate=gate,note=note))

    for t,civ,en,zh,mask,ent,zht,note in read('civilizations'):
        add(t,en,zh,ent,zht,mask,'文明专属',civ=civ,note=note)
    for t,en,zh,mask,theme,ent,zht,gate,note in read('concepts'):
        add(t,en,zh,ent,zht,mask,'附件通用',gate=gate,note=note)
    for t,name in zip(TIERS,['silver','gold','prismatic']):
        for en,zh,ent,zht,mask in read(name):
            add(t,en,zh,ent,zht,mask,'原创通用')
    for code,art,en,zh,ent,zht,mask in read('additions'):
        # Keep the original review ID across tier changes, including P144 -> G160.
        review=next((r for r,c in RECODED.items() if c==code),code)
        if int(review[1:]) >= {'S':132, 'G':145, 'P':144}[review[0]]:
            next_num[review[0]]=int(review[1:])
        add(review[0],en,zh,ent,zht,mask,'原创通用')
        assert proposals[-1]['code']==code
        proposals[-1]['art']=art
    assert len({p['code'] for p in proposals})==len(proposals) and len({p['id'] for p in proposals})==len(proposals)
    return proposals

def main():
    proposals = [p for p in read_proposals() if p['mask']]
    live_names=set()
    for path in [ROOT/'Hextech Mayhem - Localization.xml',ROOT/'gameplay/CHM_ExpansionText.xml']:
        for entry in ElementTree.parse(path).iter('Row'):
            if entry.get('Tag','').endswith('_NAME'):
                live_names.add(entry.findtext('Text','').casefold())
    for language in ('en', 'zh'):
        titles=Counter(p[language].casefold() for p in proposals)
        duplicates=[name for name,count in titles.items() if count>1]
        assert not duplicates, (language,duplicates)
        assert not (live_names & titles.keys()), (language,live_names & titles.keys())
    db=sqlite3.connect(':memory:')
    db.executescript((ROOT/'gameplay/CHM_Rules.sql').read_text(encoding='utf8'))
    active=db.execute('SELECT Code,Tier,RoundMask,NativeCiv,NeedsBarbarians,NeedsCityStates,NeedsNukes FROM CHM_Augments WHERE RoundMask<>0').fetchall()
    assert not ({r[0] for r in active} & {p['code'] for p in proposals})
    existing=Counter(r[1][0] for r in active)
    audit=[]
    for i,turn in enumerate(TURNS):
        bit=1<<i
        row=[]
        for t in TIERS:
            old=sum(1 for code,tier,mask,native,barbs,minors,nukes in active
                    if tier[0]==t and mask&bit and not any((native,barbs,minors,nukes)) and code not in OMIT)
            new=sum(1 for p in proposals if p['t']==t and p['mask']&bit and not p['civ'] and
                    p['gate'] in ('','通用'))
            # At least one of rounds 1-3 must be prismatic. Six distinct cards
            # can be seen per normal hand, one reserve per future same-tier round.
            max_prior=i-(1 if t!='P' and i>=2 else 0)
            floor=old+new-6*max_prior-(7-i)
            row.append([old,new,old+new,floor])
        audit.append(row)
    counts={t:[existing[t],sum(p['t']==t for p in proposals)] for t in TIERS}
    # Early-game cards leave the late rounds, so the late worst case sits near 40.
    for turn,row in zip(TURNS,audit):
        for tier,values in zip(TIERS,row):
            assert values[3]>=35, (turn,tier,values)
    outcome=ROOT/'dist/海克斯扩池提案与逐轮核算.html'
    template=(HERE/'proposal.html.in').read_text(encoding='utf8')
    data=dict(cards=proposals,turns=TURNS,audit=audit,counts=counts,omit=sorted(OMIT))
    outcome.write_text(template.replace('__PROPOSAL__',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')),encoding='utf8')
    print(counts)
    for turn,row in zip(TURNS,audit):
        print(turn, [(v[2],v[3]) for v in row])
    return audit

if __name__=='__main__':
    main()
