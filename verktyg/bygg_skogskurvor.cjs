// Bygger road2zero/data/skogskol_kurvbibliotek.csv med Skogskolmodellens egen motor.
//
// Användning: node verktyg/bygg_skogskurvor.cjs <sökväg till skogsmotor_10_6.js> [utfil]
// Motorn finns i Skogskolmodellens repo (modell/skogsmotor_10_6.js) och, identisk, i Malmö kolkarta.
//
// Standardval (användarens beslut 0.41.0): Skogskolmodellen 10.6, södra Sverige, ståndortsindex H100 24 m för alla
// trädslag (som kolkartan och Skogskolmodellens förval), förädlingsvinst 0 %. Referensen är fortsatt nuvarande
// markanvändning. Kurvor:
//   befintlig_skog|forest|<trädslag>|natural|<ålder>      befintlig skog som växer fritt, 40 och 80 år (förlorad tillväxt)
//   nybeskogning|<mark>|<trädslag>|<skötsel>|             ny skog utan förädlingsvinst (standard)
//   nybeskogning|<mark>|<trädslag>|<skötsel>|fv<N>        ny skog med N % förädlingsvinst (tillval: 10, 15, 20, 25)
// Hårdgjord mark som återställs fullt (restorationScenario 'full'), som i det tidigare biblioteket.
'use strict';
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const motor = path.resolve(process.argv[2] || '');
const ut = process.argv[3] || path.join(__dirname, '..', 'road2zero', 'data', 'skogskol_kurvbibliotek.csv');
const FM = require(motor);
if (FM.MODEL_VERSION !== '10.6') throw new Error(`Skogskolmodellen ${FM.MODEL_VERSION}, väntade 10.6`);
const AR = 100, FV = [0, 10, 15, 20, 25];

function kor(extra) {
  const o = Object.assign({}, FM.DEFAULT_INPUTS, {areaHa: 1, region: 'south', analysisYears: 200, referenceScenario: 'continuedLandUse',
    projectProductivityMethod: 'h100', projectProductivityValue: 24, breedingGain: 0}, extra);
  if (o.currentLandUse !== 'sealed' || o.soilType === 'organic') o.restorationScenario = 'notApplicable';
  return FM.simulate(o);
}
const rader = ['kurva;ar;netto_arligt_tCO2_ha;netto_kumulativt_tCO2_ha;projekt_ekosystem_tC_ha'];
function skriv(namn, r) {
  for (let a = 0; a <= AR; a++) {
    const x = r.rows[a];
    rader.push([namn, a, +x.netAnnualCo2.toFixed(4), +x.netCumulativeCo2.toFixed(3), +x.projectEcosystemC.toFixed(3)].join(';'));
  }
}
for (const mark of ['cropland', 'grassland', 'sealed'])
  for (const art of ['spruce', 'pine', 'mixed', 'beech'])
    for (const sk of ['natural', 'continuous'])
      for (const fv of FV) {
        const extra = {projectType: 'new', currentLandUse: mark, projectSpecies: art, projectForestScenario: sk, projectStartAge: 0,
          initialLiveC: 0, breedingGain: fv / 100};
        if (mark === 'sealed') extra.restorationScenario = 'full';
        skriv(`nybeskogning|${mark}|${art}|${sk}|${fv ? 'fv' + fv : ''}`, kor(extra));
      }
for (const art of ['spruce', 'pine', 'conifers', 'mixed', 'beech'])
  for (const alder of [40, 80])
    skriv(`befintlig_skog|forest|${art}|natural|${alder}`, kor({projectType: 'existing', currentLandUse: 'forest', projectSpecies: art,
      projectForestScenario: 'natural', projectStartAge: alder}));
fs.writeFileSync(ut, rader.join('\n') + '\n');
const sha = crypto.createHash('sha256').update(fs.readFileSync(motor)).digest('hex');
console.log(`${ut}: ${rader.length - 1} rader, Skogskolmodellen ${FM.MODEL_VERSION}, motorns sha256 ${sha}`);
