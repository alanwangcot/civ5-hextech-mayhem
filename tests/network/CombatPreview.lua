-- Called by tests/network/run.py with the real BNW EnemyUnitPanel calculation
-- statements after applying CHM's preview patch.
return function(cityMelee, unitMelee, cityRanged, unitRanged)
    local function unit(id)
        return {
            id=id, GetDamage=function() return 0 end,
            GetCombatDamage=function(self,strength,other,damage,random,fromCity,toCity,victim)
                assert(type(random)=="boolean" and type(fromCity)=="boolean" and type(toCity)=="boolean")
                return victim and victim.id or 0
            end,
            GetRangeCombatDamage=function(self,victim,city,random)
                assert(random==false)
                return (victim or city).id
            end
        }
    end
    local mine,enemy,city=unit(17),unit(29),unit(33)
    local attack,retaliation=cityMelee(mine,enemy,city)
    assert(attack==0 and retaliation==mine.id)
    attack,retaliation=unitMelee(mine,enemy,city)
    assert(attack==enemy.id and retaliation==mine.id)
    assert(cityRanged(mine,enemy,city)==city.id)
    assert(unitRanged(mine,enemy,city)==enemy.id)
    print("Civ V Lua: stock unit/city, melee/ranged previews forwarded each actual damage recipient.")
end
