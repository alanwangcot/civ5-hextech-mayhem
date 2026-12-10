"""Economy amounts and strategic durations in the expansion design, in Quick units."""
import re

SPEEDS = (67, 100, 150, 300)

# Values here are explicit card parameters. Percentages, yields per turn, units,
# HP, XP and tiles keep their original units. Keep punctuation outside the match.
VARIABLE = {
    'G73':(15,10), 'S66':(3,), 'S68':(20,), 'G98':(15,),
    'S71':(15,), 'S73':(20,), 'S74':(15,7), 'S76':(12,), 'S77':(12,),
    'S78':(15,), 'S83':(50,3,12), 'S86':(15,), 'S87':(12,), 'S88':(10,8),
    'S89':(5,15), 'S92':(12,), 'S94':(15,), 'S95':(18,), 'S96':(15,),
    'S97':(15,), 'S98':(10,18), 'S99':(12,), 'S100':(10,), 'S101':(20,),
    'S102':(12,6), 'S103':(15,), 'S104':(10,), 'S105':(50,),
    'S107':(30,120), 'S108':(12,24), 'S110':(12,24,72), 'S112':(50,8),
    'S113':(15,), 'S114':(20,3,15), 'S115':(18,25,100,30), 'S116':(15,),
    'S117':(15,), 'S118':(30,), 'S119':(10,), 'S120':(12,),
    'G82':(25,), 'G84':(3,), 'G96':(30,), 'G97':(15,), 'G102':(10,5),
    'G111':(20,15), 'G113':(20,), 'G122':(40,), 'G123':(30,), 'G126':(12,96),
    'G127':(30,40), 'G128':(30,), 'G130':(18,), 'G134':(20,10), 'P83':(20,), 'P87':(60,10),'P103':(27,100,25),
    'P104':(4,), 'P120':(120,15), 'P122':(5,), 'P131':(15,), 'P135':(15,), 'P136':(15,),
    'G137':(20,),
    'G138':(8, 30, 5),
    'G140':(5,),
    'S129':(5, 10),
    'S130':(20,),
}
NUMBER = re.compile(r'(?<![\d.])\d+(?![\d.%％])')

def duel_turns(speed):
    """G77 lasts 15, 20, 25 or 30 turns on Quick, Standard, Epic or Marathon."""
    return 15 if speed<=67 else 20 if speed<=100 else 25 if speed<=150 else 30

def apostle_faith(speed):
    """S123 costs BNW's Faith price for FaithCost 300: Train percent, rounded down to tens."""
    return 300*speed//100//10*10

def scaled_text(code, text, speed):
    if code=='G77':
        return text.replace('15', str(duel_turns(speed)), 1)
    if code=='S123':
        return text.replace('200', str(apostle_faith(speed)), 1)
    values = VARIABLE.get(code, ())
    def value(match):
        amount = int(match.group())
        return str((amount*speed+33)//67) if amount in values else match.group()
    return NUMBER.sub(value, text) if values and speed!=67 else text
