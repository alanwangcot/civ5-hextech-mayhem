#pragma once
// Use real SDK functions for the combat paths. Only the underlying vanilla
// damage roll and Lua C-stack access are fixtures, to compare identical rolls.
enum {DOMAIN_AIR=50};
#define VALIDATE_OBJECT
struct lua_State {
    CvUnit* original; CvUnit* recipient;
    int damage,result;
    CvCity* city=nullptr;
    bool retaliation=false;
};
static int lua_tointeger(lua_State* l,int index) {return index==2 ? l->damage : 0;}
static bool lua_toboolean(lua_State* l,int i) {return (i==7 && l->city) || (i==9 && l->retaliation);}
static bool lua_isboolean(lua_State* l,int i) {return i==9 && l->retaliation;}
static bool lua_istable(lua_State* l,int i) {return (i==9 && l->city) || (i==8 && l->recipient);}
static int lua_gettop(lua_State* l) {return l->recipient ? 8 : 7;}
static void lua_pushinteger(lua_State* l,int value) {l->result=value;}
struct CvLuaUnit {
    static CvUnit* GetInstance(lua_State* l,int n=1,bool=true) {return n==8 ? l->recipient : l->original;}
    static int lGetCombatDamage(lua_State*);
};
struct CvLuaCity {
    static CvCity* GetInstance(lua_State* l,int,bool) {return l->city;}
};
namespace ChmPoolP {
    using ChmEffects::Owned;
#include "PoolCombatRules.inc"
}
using std::max;
#include "StagedUnitHooks.inc"
#undef VALIDATE_OBJECT
#include "poolp/Scenarios.inc"

static int combatPreview(CvUnit& attacker,CvUnit* recipient,int base) {
    lua_State l={&attacker,recipient,base,-1};
    assert(CvLuaUnit::lGetCombatDamage(&l)==1);
    return l.result;
}
static void poolCombatPreview(CvPlayer& p,CvUnit& attacker,CvUnit& enemy,CvUnit& support) {
    auto grant=[&](int card){
        ChmEffects::Owned item={};item.card=card;item.player=p.GetID();item.lastTurn=-1;
        GC.game.effects.Add(item);
    };
    grant(ChmPoolP::Arms);grant(ChmPoolP::Ram);grant(ChmPoolP::Fortify);
    attacker.combat=true;attacker.range=0;support.combat=true;support.range=2;enemy.combat=true;
    support.setXY(attacker.getX()+1,0);
    auto totals=meleeTotals(attacker,&enemy,35,27);
    assert(totals.second==attacker.getDamage());
    lua_State ret={&enemy,&attacker,27,-1};ret.retaliation=true;
    CvLuaUnit::lGetCombatDamage(&ret);assert(ret.result==0);
    support.setXY(attacker.getX()+4,0);
    CvLuaUnit::lGetCombatDamage(&ret);assert(ret.result>0);
    CvCity city;city.owner=enemy.getOwner();city.x=enemy.getX();
    lua_State siege={&attacker,nullptr,35,-1};siege.city=&city;
    CvLuaUnit::lGetCombatDamage(&siege);assert(siege.result==50);
    auto ram=ChmPoolP::held(p.GetID(),ChmPoolP::Ram);ram->lastTurn=GC.game.getGameTurn();ram->cityCredits[attacker.GetID()]=1;
    CvLuaUnit::lGetCombatDamage(&siege);assert(siege.result==35);
    // The original attacker also has Glass Cannon. Test fortification on the support unit alone.
    support.fortifyTurns=0;
    assert(rangedFinish(&support,4000)==40 && airFinish(&support,4000)==40);
    support.fortifyTurns=2;
    assert(cityFinish(&support,4000)==40);
    assert(rangedFinish(&support,4000)==30);
    assert(airFinish(&support,4000)==30);
    ChmCombat::Rows rows;
    assert(ChmPoolP::fortifiedDamage(&support,41,&rows)==30);
    assert(rows.size()==1 && rows[0].card==ChmPoolP::Fortify && rows[0].value==-25);
    assert(ChmPoolP::fortifiedDamage(&support,1,NULL)==1);
    rows.clear();
    grant(ChmPoolP::LastStand);
    grant(ChmPoolP::HomeField);
    grant(ChmPoolP::Packs);
    CvPlot road;road.owner=p.GetID();road.route=1;
    int damage=attacker.dmg;
    attacker.dmg=50;
    assert(ChmPoolP::combatBonus(attacker,&road,true,&rows)==35);
    assert(rows.size()==1 && rows[0].card==ChmPoolP::HomeField && rows[0].value==35);
    rows.clear();
    attacker.dmg=51;
    assert(ChmPoolP::combatBonus(attacker,&road,false,&rows)==40);
    assert(rows.size()==2 && rows[0].card==ChmPoolP::LastStand && rows[0].value==15 && rows[1].value==25);
    attacker.dmg=67;
    assert(ChmPoolP::combatBonus(attacker,&road,false)==40);
    attacker.dmg=68;
    assert(ChmPoolP::combatBonus(attacker,&road,false)==50);
    // A ranged attack keeps the other bonuses only. Defending with ranged strength gets this one too.
    rows.clear();
    assert(ChmPoolP::combatBonus(attacker,&road,false,&rows,true)==25);
    assert(rows.size()==1 && rows[0].card==ChmPoolP::HomeField);
    assert(ChmPoolP::combatBonus(attacker,&road,true,NULL,true)==60);
    assert(ChmPoolP::doubleFlanking(attacker) && !ChmPoolP::doubleFlanking(support));
    rows.clear();
    attacker.dmg=damage;
    assert(ChmPoolP::combatBonus(enemy,&road,false,&rows)==0 && rows.empty());
    std::cout<<"Passed: adjacent fire support cancels actual and preview retaliation, first city strike and entrenched ranged/air damage.\n";
}

static void testSdkUnitHooks(CvPlayer& p,CvUnit& defender,int archer) {
    CvUnit* attacker=p.initUnit(archer,18,0,0,0,true);
    pick(p,76,1);
    assert(!Use(p,76,attacker->id,0));
    ChmUnits::OnTrainedOrPurchased(*attacker);
    assert(attacker->m_iNumAttacks==2 && Remaining(p,76)==4);
    assert(!attacker->isOutOfAttacks() && attacker->canMoveAfterAttacking());
    attacker->setMadeAttack(true);
    assert(!attacker->isOutOfAttacks() && attacker->canMoveAfterAttacking());
    attacker->setMadeAttack(true);
    assert(attacker->isOutOfAttacks());
    attacker->setMadeAttack(false);
    assert(!attacker->isOutOfAttacks());
    attacker->blitz=true;
    attacker->setMadeAttack(true);attacker->setMadeAttack(true);
    assert(!attacker->isOutOfAttacks()); // Stock Blitz keeps its normal precedence.
    defender.setMadeAttack(true);
    assert(defender.isOutOfAttacks()); // Untouched BNW one-attack case.

    pick(p,54,1);
    ChmEconomy::Trained(attacker);
    assert(!Use(p,54,attacker->id,0));
    attacker->dmg=4;defender.dmg=6;
    auto damage=meleeTotals(*attacker,&defender,39,13);
    assert(damage.first==45 && damage.second==23);
    assert(combatPreview(*attacker,&defender,39)==damage.first-defender.dmg);
    assert(combatPreview(defender,attacker,13)==damage.second-attacker->dmg);
    assert(combatPreview(defender,nullptr,13)==13);
    damage=meleeTotals(defender,attacker,13,39);
    assert(damage.first==23 && damage.second==45);
    assert(rangedFinish(attacker,3999)==58 && rangedFinish(&defender,3999)==39);
    assert(airFinish(attacker,3999)==58 && cityFinish(attacker,3999)==58);
    CvUnit* support=p.initUnit(archer,22,0,0,0,true);
    poolCombatPreview(p,*attacker,defender,*support);
    poolEconomyAndArmy();
    std::cout<<"Passed: BNW SDK double-attack limit/reset, melee damage and preview recipient, ranged/air/city damage.\n";
}
