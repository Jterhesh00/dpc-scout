"""Research-based, host-stage-confirmed nursery scouting advisories.

These are deliberately cautious DPC weather cues, not disease severity
predictions or imported crop-specific forecasting algorithms. The weather-only pass is independent of plant stage; the host-stage module
adds eligibility and distinguishes uncertain tissue from active advisories. No weather cue establishes that inoculum is present.
The original Excel workbook is preserved; this module supplies a
versioned overlay of the additional advice and its sources.
"""
STAGE_REQUIRED="Confirm host stage"
ADVICE="Weather advisory"
CLEAR="Not triggered"
INCOMPLETE="Incomplete"

# Source URLs refer to host-specific advisory evidence. Numeric operational
# filters that are not published infection thresholds are expressly noted.
PROFILES={
 "FIRE_BLIGHT": {
  "stage":"Apple, crabapple or pear — open blossoms",
  "hosts":"Malus (apple, crabapple) and Pyrus (pear); other susceptible Rosaceae remain reference guidance",
  "source":"https://extension.psu.edu/home-garden-fire-blight",
  "additional":"https://extension.psu.edu/tree-fruit-disease-predicting-infection-periods-to-apply-protection",
  "rule":"Open blossoms + estimated wetting at 70–81°F. Published favorable band, not CougarBlight/Maryblyt; inoculum, blossom age, heat accumulation and orchard history are not scored.",
  "action":"Inspect open blossom clusters and susceptible shoots for browning or blight; confirm local disease history.",
 },
 "BROWN_ROT":{
  "stage":"Prunus — open blossoms (peach, plum, cherry, apricot)",
  "hosts":"Prunus (peach, plum, cherry, apricot, nectarine) with open blossoms",
  "source":"https://extension.wvu.edu/lawn-gardening-pests/plant-disease/tree-fruit-disease/brown-rot-in-stone-fruit",
  "additional":"https://www.canr.msu.edu/ipm/uploads/files/StoneFruitIPM_AmericanBrownRot6.pdf",
  "rule":"Five consecutive estimated wet hours at 68–77°F during open bloom. Blossom-stage scouting cue; mature/ripe fruit risk is not evaluated.",
  "action":"Check blossoms and adjacent shoots for brown blight, dead flower clusters, or gumming.",
 },
 "ANTHRACNOSE":{
  "stage":"Sycamore — first two weeks after leaf emergence",
  "hosts":"Platanus (sycamore) within approximately 14 days after first leaves emerge; other hosts need separate models",
  "source":"https://extension.colostate.edu/resource/sycamore-anthracnose/",
  "additional":"https://pnwhandbooks.org/plantdisease/host-disease/sycamore-platanus-spp-anthracnose",
  "rule":"Cool wet period with trailing 24-hour mean below 60°F during early leafing. DPC short-term cue informed by published two-week mean-temperature response, not the full two-week model.",
  "action":"Inspect expanding sycamore leaves and shoots for vein-associated necrosis, distortion or blight.",
 },
 "TAR_SPOT":{
  "stage":"Maple — newly expanding leaves",
  "hosts":"Acer (maple) during early leaf expansion; not a universal leaf-blotch model",
  "source":"https://homegarden.cahnr.uconn.edu/factsheets/tar-spot-of-maple/",
  "additional":"https://hyg.ipm.illinois.edu/article.php?id=742",
  "rule":"Estimated rain or persistent wetting (DPC filter: 4 consecutive wet hours) if maple foliage is expanding. No published universal temperature/wetness infection threshold is claimed.",
  "action":"Check expanding maple foliage and overwintered leaf litter after wet periods; look for yellow/green spots and later tar-like lesions.",
 },
 "ALTERNARIA":{
  "stage":"Alternaria-susceptible annuals/perennials — active foliage",
  "hosts":"Aster, Calendula, Coreopsis, Dianthus, Gypsophila, Helianthus, Iris, Ligularia, Pelargonium, Platycodon, Shasta daisy, Stokesia, Zinnia and susceptible ornamental foliage",
  "source":"https://www.canr.msu.edu/ipm/uploads/files/HerbPerennials/Alternarialeafspot.pdf",
  "additional":"https://ipm.illinois.edu/diseases/rpds/655.pdf",
  "rule":"Warm wet foliage: 65–85°F and at least 6 consecutive estimated wet hours. DPC provisional filter based on warm/wet evidence, not a universal infection threshold or TOMCAST.",
  "action":"Inspect lower leaves for expanding concentric or dark leaf spots and blighting, especially in dense crop blocks.",
 },
 "SEPTORIA":{
  "stage":"Septoria-susceptible perennials — active foliage",
  "hosts":"Rudbeckia, Echinacea, Chrysanthemum, Coreopsis, Heuchera, Monarda, Veronica and other susceptible herbaceous perennials",
  "source":"https://www.canr.msu.edu/ipm/uploads/files/HerbPerennials/Septorialeafspot.pdf",
  "additional":"https://www.missouribotanicalgarden.org/gardens-gardening/your-garden/help-for-the-home-gardener/advice-tips-resources/insects-pests-and-problems/diseases/fungal-spots/leaf-spots-of-rudbeckia",
  "rule":"Liquid rain/splash cue plus at least 2 consecutive estimated wet hours (DPC filter, not an infection threshold). No ornamental TOMCAST score is calculated.",
  "action":"Inspect lower foliage for tan or purplish spots with dark fruiting structures; inspect dense susceptible blocks after splash events.",
 },
 "SCLEROTINIA":{
  "stage":"White-mold-susceptible ornamentals — dense or flowering canopy",
  "hosts":"Susceptible herbaceous annuals/perennials and potted flowering ornamentals with dense canopy or aging petals",
  "source":"https://ipm.ucanr.edu/agriculture/floriculture-and-ornamental-nurseries/cottony-rot/",
  "additional":"https://extension.usu.edu/planthealth/ipm/notes_ag/veg-white-mold",
  "rule":"Cool, moist canopy cue: 60–70°F and 6 consecutive likely/possible wet hours (DPC screening duration). Check actual lower-canopy moisture, irrigation and substrate; not Sporecaster.",
  "action":"Check stems near media and aging petals in dense blocks for white cottony mycelium, black sclerotia or wilt.",
 },
}

def enrich_library(library):
    """Overlay current implemented guidance without changing workbook data."""
    result=library.copy()
    for mid,profile in PROFILES.items():
        mask=result["Model ID"].eq(mid)
        values={
            "Key hosts":profile["hosts"], "Research source":profile["source"],
            "Additional source":profile["additional"],
            "Environmental / host requirements":"Required susceptible stage: "+profile["stage"]+". Susceptible host and inoculum must be present.",
            "Forecast approach":"Host-stage-dependent weather advisory",
            "Model-specific rule / limitations":profile["rule"],
            "Parameter basis":"Published host-specific guidance; any DPC operational filter is explicitly labeled in the rule.",
            "Development status":"Implemented conditional scouting advisory; uses estimated or grower-confirmed host stage; requires field validation.",
            "Scouting action":profile["action"],
        }
        for col,value in values.items():
            if col in result.columns: result.loc[mask,col]=value
    downy=result["Model ID"].eq("DOWNY_MILDEW")
    result.loc[downy,"Environmental / host requirements"]="Confirm susceptible green foliage, host/pathogen identity and actual leaf wetting; host-specific downy mildews do not share a universal infection threshold."
    result.loc[downy,"Development status"]="Existing cool humid-night cue; host-stage verification required. Not a validated general ornamental infection model."
    result.loc[downy,"Additional source"]="https://ipm.ucanr.edu/agriculture/floriculture-and-ornamental-nurseries/downy-mildew/"
    general=result["Model ID"].eq("FUNGAL_LEAF_SPOTS")
    result.loc[general,"Research source"]="https://www.extension.umd.edu/resource/fungal-leaf-spots-shrubs"
    result.loc[general,"Model-specific rule / limitations"]="Different fungal pathogens and hosts require different thresholds. This general reference is not scored and does not duplicate the named disease advisories."
    return result

def evaluate_profile(mid,rows,temps,cues,rain,dates,confirmed):
    """One (date,status,reason,trigger) per report day.
    Confirmations describe actual local susceptible stock; they apply to the
    displayed reporting window only and are never inferred from a month.
    Weather cues are evaluated at hourly resolution and span midnight.
    """
    profile=PROFILES[mid]
    if mid not in confirmed:
        return [(d,STAGE_REQUIRED,"Confirm susceptible host and stage: "+profile["stage"]+". No infection advisory has been evaluated.",None) for d in dates]
    from wetness import LIKELY,POSSIBLE,UNKNOWN,FROZEN
    n=len(rows)
    known=[t is not None and bool(r["Data present"]) for t,r in zip(temps,rows)]
    wet=[k and c in {LIKELY,POSSIBLE} for k,c in zip(known,cues)]
    wet_known=[k and c!=UNKNOWN for k,c in zip(known,cues)]
    hits=[None]*n
    required=wet_known.copy()
    run=0
    possible_run=0
    for i,(t,k,c) in enumerate(zip(temps,known,cues)):
        temp_ok=k and t>32
        if mid=="BROWN_ROT": temp_ok=temp_ok and 68<=t<=77
        elif mid=="ALTERNARIA": temp_ok=temp_ok and 65<=t<=85
        elif mid=="SCLEROTINIA": temp_ok=temp_ok and 60<=t<=70
        elif mid=="FIRE_BLIGHT": temp_ok=temp_ok and 70<=t<=81
        run=run+1 if temp_ok and wet[i] else 0
        possible_run=(possible_run+1 if c==POSSIBLE else possible_run) if run else 0
        uncertain=" (includes possible wetting)" if possible_run else " (estimated likely wetting)"
        if mid=="FIRE_BLIGHT":
            if temp_ok and wet[i]:
                hits[i]=f"Estimated wetting at {t:g}°F if open blossoms are present; favorable blossom conditions, not an EIP or CougarBlight result."+uncertain
        elif mid in {"BROWN_ROT","ALTERNARIA","SCLEROTINIA"}:
            limit=5 if mid=="BROWN_ROT" else 6
            if run>=limit:
                band={"BROWN_ROT":"68–77","ALTERNARIA":"65–85","SCLEROTINIA":"60–70"}[mid]
                extra=" Check actual dense-canopy and substrate moisture." if mid=="SCLEROTINIA" else ""
                hits[i]=f"{run} consecutive estimated wet hours at {band}°F"+uncertain+f"; {'published blossom cue' if mid=='BROWN_ROT' else 'provisional DPC scouting filter'} ({limit} h)."+extra
        elif mid=="ANTHRACNOSE":
            # A shorter rolling mean is a weather cue only, not a substitute
            # for the published 14-day post-leaf-out severity response.
            start=max(0,i-23)
            recent=temps[start:i+1]
            complete=len(recent)==24 and all(known[start:i+1])
            required[i]=required[i] and complete
            if complete and temp_ok and wet[i] and sum(recent)/24<60:
                hits[i]=f"Estimated wetting during {sum(recent)/24:.1f}°F trailing 24-hour mean; if sycamore is in early leafing."+uncertain+" This is a short-term cool/wet scout cue."
        elif mid=="TAR_SPOT":
            if temp_ok and ((rain[i][0] or rain[i][1]) or run>=4):
                hits[i]="Rain/sustained estimated wetting if maple foliage is expanding; inspect susceptible leaves. No numeric infection score."
        elif mid=="SEPTORIA":
            # Splash must occur during the current wet run.
            if run>=2 and any(a or b for a,b in rain[max(0,i-run+1):i+1]):
                hits[i]=f"Rain/splash and {run} consecutive estimated wet hours"+uncertain+" if susceptible perennial foliage is present; not a TOMCAST infection score."
    results=[]
    for d in dates:
        group=[i for i,r in enumerate(rows) if r["Date"]==d]
        missing=sum(not required[i] for i in group)
        hit=next((i for i in group if hits[i]),None)
        if hit is not None:
            results.append((d,ADVICE,hits[hit]+(f" ({missing} hour(s) with incomplete inputs.)" if missing else ""),rows[hit]["Time"].strftime("%H:%M %Z")))
        elif not group or missing:
            results.append((d,INCOMPLETE,"No cue identified in represented hours; required weather inputs are incomplete.",None))
        else:
            results.append((d,CLEAR,"Working weather cue not reached assuming susceptible host stage; this does not rule out disease.",None))
    return results
