"""Economy amounts and strategic durations in the expansion design, in Quick units."""
import re

SPEEDS = (67, 100, 150, 300)

# Values here are explicit card parameters. Percentages, yields per turn, units,
# HP, XP and tiles keep their original units. Keep punctuation outside the match.
VARIABLE = {
    'G73':(15,10), 'S66':(3,), 'S68':(20,), 'G98':(15,),
    'S71':(15,), 'S73':(20,), 'S74':(15,7), 'S77':(20,),
    'S83':(50,3,12), 'S86':(15,), 'S87':(12,), 'S88':(10,),
    'S89':(5,15), 'S92':(12,), 'S94':(10,), 'S95':(18,), 'S96':(20,),
    'S97':(15,), 'S98':(10,18), 'S99':(12,), 'S100':(10,), 'S101':(10,),
    'S102':(12,6), 'S103':(15,), 'S104':(10,), 'S105':(50,),
    'S107':(75,120), 'S108':(12,24), 'S110':(18,36,108), 'S112':(50,8),
    'S114':(20,3,15), 'S115':(18,25,100,30), 'S116':(15,),
    'S117':(15,), 'S118':(60,), 'S119':(10,), 'S120':(12,),
    'G84':(3,), 'G96':(30,), 'G97':(15,), 'G102':(10,5), 'G77':(5,20),
    'G111':(20,15), 'G113':(20,), 'G122':(40,), 'G123':(30,), 'G126':(12,96),
    'P65':(60,), 'G82':(20,), 'G117':(30,), 'G127':(30,), 'G128':(30,), 'G130':(18,), 'G134':(20,10), 'P83':(10,), 'P87':(60,10),'P103':(27,100,25),
    'P99':(2,), 'P104':(2,), 'P120':(120,8), 'P122':(5,), 'P131':(15,), 'P135':(30,), 'P136':(15,),
    'G137':(20,),
    'S131':(8, 20, 4),
    'G140':(5,),
    'S129':(5, 10),
    'S130':(20,),
    'G155':(20,), 'G160':(10,),
}
# S131 has a fixed 4 Population minimum and a speed-scaled 4 Production per citizen.
NUMBER = re.compile(r'(?<![\d.])\d+(?![\d.%％])(?!\s*(?:Population\b|人口))')

def apostle_faith(speed):
    """S123 costs BNW's Faith price for FaithCost 300: Train percent, rounded down to tens."""
    return 300*speed//100//10*10

def scaled_text(code, text, speed):
    if code=='S123':
        return text.replace('200', str(apostle_faith(speed)), 1)
    values = VARIABLE.get(code, ())
    def value(match):
        amount = int(match.group())
        return str((amount*speed+33)//67) if amount in values else match.group()
    return NUMBER.sub(value, text) if values and speed!=67 else text
