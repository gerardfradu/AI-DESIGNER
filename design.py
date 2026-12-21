import math
import random
import re
import unicodedata
from .photos import photo_key, subframe
from qgis.core import QgsGeometry as G, QgsPointXY as P, QgsWkbTypes as W

# Label, colour, geometry, default dimension in metres
ITEMS = {
 'verde':('Lawn','#b8d995','area',0), 'parterre':('Flowerbed','#e6acb7','area',0),
 'plaza':('Plaza','#e2ccb3','area',0), 'juegos':('Playground','#efaa67','area',0),
 'edificio':('Building','#ae9a90','area',0), 'pista':('Court','#96c5ab','area',0),
 'rectangulo':('Rectangle','#c7bde4','area',0), 'circulo':('Circle','#a6c8cf','area',0),
 'estanque':('Pond','#65bad1','area',0), 'isla':('Island','#bae190','area',0),
 'rio':('River','#55b5d7','line',12), 'canal':('Canal','#78c4d6','line',6),
 'camino':('Path','#f7e7c7','line',3), 'puente':('Bridge','#996a48','line',4),
 'arbol':('Tree','#308451','point',6), 'banco':('Bench','#855335','point',2),
 'mirador':('Lookout','#bc7851','point',4), 'grupo':('Grove','#348657','point',5),
 'fila':('Row','#368557','line',5), 'rejilla':('Grid','#248250','area',5)
}
SURFACES = {
    'gravel':('Gravel','#bdb2a0'), 'redbrick':('Brick patio','#c78265'),
    'pool':('Pool','#66d4e5'), 'beach':('Beach','#f2dcab'),
    'marsh':('Wetland','#93ae83'), 'meadow':('Meadow','#bacd74'),
    'dry':('Dry grass','#ddc889'), 'crop':('Cropland','#97b869'),
    'vine':('Vineyard','#afb56c'), 'reed':('Reed bed','#b4b96c'),
    'orchard':('Orchard','#8fb76b'), 'roof':('Tile roof','#d17f67'),
    'parking':('Parking','#a4a6aa'), 'deck':('Deck','#d2ad89'),
    'solar':('Solar field','#547896'), 'garden':('Garden beds','#a6c472'),
    'field':('Bare earth','#bd8b67')
}
ROUTES = {
    'asphalt':('Road','#767c81',7), 'cycle':('Cycle lane','#ce6455',2.5),
    'trail':('Dirt trail','#cfa676',2), 'tarmac':('Sidewalk','#c5c6c6',2),
    'hedge':('Hedge','#4d783f',1.5), 'rail':('Railway','#706459',4)
}
ITEMS.update({k:(label,color,'area',0) for k,(label,color) in SURFACES.items()})
ITEMS.update({k:(label,color,'line',size) for k,(label,color,size) in ROUTES.items()})
MATERIALS = {k:k for k in (*SURFACES,*ROUTES)}
MATERIALS.update(dict(verde='grass',isla='grass',parterre='flower',rio='water',
    estanque='water',canal='water',camino='sand',puente='wood',plaza='stone',
    edificio='roof',juegos='play',pista='tennis',rectangulo='gravel',circulo='stone'))

# Additional landscape materials and site furniture.
DETAILS = {
    'woodland':('Woodland','#507748','area',0,'woodland'),
    'shrubbery':('Shrub bed','#677f3a','area',0,'hedge'),
    'groundcover':('Groundcover','#789156','area',0,'marsh'),
    'mulch':('Mulch','#7d503b','area',0,'mulch'),
    'cobble':('Cobblestones','#928b81','area',0,'cobble'),
    'pavers':('Paved terrace','#a79c8a','area',0,'stone'),
    'rain_garden':('Rain garden','#799762','area',0,'rain'),
    'sandpit':('Sandpit','#e5c694','area',0,'sand'),
    'sports_turf':('Sports turf','#679753','area',0,'soccer'),
    'garden_plot':('Allotment','#829252','area',0,'garden'),
    'market':('Market square','#aa8a72','area',0,'redbrick'),
    'skate':('Skate park','#999693','area',0,'stone'),
    'gravel_path':('Gravel path','#a89582','line',2.2,'gravel'),
    'boardwalk':('Boardwalk','#a37448','line',2.5,'wood'),
    'esplanade':('Esplanade','#c4b8a5','line',6,'stone'),
    'seawall':('Stone wall','#858384','line',1,'cobble'),
    'driveway':('Driveway','#858585','line',4,'asphalt'),
    'drainage':('Swale','#789260','line',3,'rain'),
    'fountain':('Fountain','#63a8b7','point',5,'fountain'),
    'gazebo':('Gazebo','#975a41','point',6,'gazebo'),
    'picnic':('Picnic table','#99734f','point',3,'picnic'),
    'flowerpot':('Planter','#aa745f','point',2.5,'flowerpot'),
    'boulder':('Boulder','#898279','point',4,'boulder'),
    'conifer':('Conifer','#3f6941','point',6,'conifer'),
    'palm':('Palm','#4f824c','point',7,'palm'),
    'bike_rack':('Bike rack','#818788','point',2.5,'bike_rack'),
    'bollard':('Bollard','#797d7d','point',.65,'bollard'),
    'streetlight':('Streetlight','#919089','point',2.1,'streetlight'),
    'swing':('Swing set','#287da2','point',3,''),
    'slide':('Playground slide','#e17d3d','point',3,''),
    'climbing_frame':('Climbing frame','#7654a1','point',4,''),
    'seesaw':('Seesaw','#d49c36','point',3,''),
    'carousel':('Playground carousel','#c25372','point',3.5,''),
    'crosswalk':('Crosswalk','#f2f0e8','area',0,''),
    'lane_marking':('Road marking','#f3e7ad','area',0,''),
    'bus_stop':('Bus stop','#397e9a','point',3,''),
    'traffic_light':('Traffic light','#d84343','point',1.2,''),
    'median':('Road median','#6d9155','area',0,''),
    'roundabout':('Roundabout','#81a967','area',0,''),
    'hospital_building':('Hospital building','#aebfc8','area',0,''),
    'clinic_building':('Clinic building','#c2d0d2','area',0,''),
    'parking_lot':('Parking lot','#a4a6aa','area',0,'parking'),
    'parking_space':('Parking bay','#e9e9df','area',0,''),
    'accessible_parking':('Accessible parking','#377eaa','point',2.5,''),
    'ambulance_bay':('Ambulance bay','#ce7067','area',0,''),
    'emergency_entry':('Emergency entrance','#c64b48','point',2.5,''),
    'dropoff':('Patient drop-off','#858585','area',0,'asphalt'),
    'helipad':('Helipad','#78919c','area',0,''),
    'wayfinding_sign':('Wayfinding sign','#376d8c','point',1.5,''),
    'medical_garden':('Healing garden','#9dbd82','area',0,'garden'),
    'bike_parking':('Covered bike parking','#627f87','point',3,'bike_rack'),
    'greenhouse':('Greenhouse','#a6c8cf','area',0,''),
    'raised_bed':('Raised garden bed','#879a55','area',0,'garden'),
    'football_pitch':('Football pitch','#679753','area',0,'soccer'),
    'basketball_court':('Basketball court','#ad8068','area',0,'tennis'),
    'tennis_court':('Tennis court','#72a77a','area',0,'tennis'),
    'sports_track':('Running track','#b66c58','area',0,'tarmac'),
    'school_building':('School building','#b99b80','area',0,'roof'),
    'stage':('Outdoor stage','#775d50','area',0,'wood'),
    'skate_bowl':('Skate bowl','#8b8b88','area',0,'stone'),
    'pump_track':('Pump track','#777e82','area',0,'asphalt'),
    'dog_agility':('Dog agility equipment','#b27f4b','point',3,''),
    'event_tent':('Event tent','#e2d5be','point',5,''),
    'beach_umbrella':('Beach umbrella','#e7ba63','point',3,''),
    'dog_run':('Off-leash area','#a1b879','area',0,'grass'),
    'amphitheater':('Outdoor amphitheater','#a88972','area',0,'stone'),
    'compost_bin':('Compost station','#795e42','point',2,''),
    'library_building':('Library','#a9977d','area',0,'roof'),
    'community_center':('Community centre','#b29476','area',0,'roof'),
    'cafe_building':('Cafe','#a86d4e','area',0,'redbrick'),
    'pavilion':('Pavilion','#92785d','area',0,'wood'),
    'public_toilet':('Public toilets','#71959a','area',0,''),
    'museum_building':('Museum','#c1a982','area',0,'stone'),
    'sports_hall':('Sports hall','#8d9da2','area',0,'roof'),
    'office_building':('Office building','#718b9b','area',0,''),
    'residential_block':('Residential block','#c29a7d','area',0,'redbrick'),
    'fire_station':('Fire station','#b86055','area',0,''),
    'police_station':('Police station','#6d8190','area',0,''),
    'transit_station':('Transit station','#828b8c','area',0,''),
    'retail_building':('Retail building','#c39b77','area',0,'redbrick'),
    'restaurant':('Restaurant','#a97956','area',0,''),
    'university_building':('University building','#ab9b81','area',0,'roof'),
    'memorial':('Memorial monument','#8c8a83','area',0,'stone'),
    'observation_deck':('Observation deck','#9a704b','area',0,'wood'),
    'rope_course':('Rope course','#966c4c','area',0,'wood'),
    'nature_play':('Nature play area','#a0835b','area',0,'mulch'),
    'bird_hide':('Bird-watching hide','#806c55','point',3,'gazebo')
}
for key,(label,color,kind,width,material) in DETAILS.items():
    ITEMS[key]=(label,color,kind,width)
    MATERIALS[key]=material
MATERIALS['banco']='bench'
MATERIALS['mirador']='deck_marker'
TREE_TYPES=('arbol','grupo','fila','rejilla','conifer','palm')
BUILDING_TYPES=frozenset({
    'edificio','hospital_building','clinic_building','greenhouse','school_building',
    'library_building','community_center','cafe_building','pavilion','public_toilet',
    'museum_building','sports_hall','office_building','residential_block','fire_station',
    'police_station','transit_station','retail_building','restaurant','university_building'
})

PRESETS=['River park','Local park','Tree plaza','Greenway','Pond walk','Tree street','Courtyard',
         'Playground','Roadway','Hospital campus','Botanic garden','Sports park',
         'Community garden','Civic square','School campus','Waterfront promenade',
         'Rain garden','Skate park','Dog park','Woodland trail','Beach park','Festival grounds',
         'University campus','Community centre campus','Commercial district',
         'Residential neighbourhood','Neighbourhood park','Pocket park',
         'Nature reserve','Memorial garden','Adventure park','Urban park','Buildings']
PRESET_ALIASES={
    'edificios':32,'conjunto de edificios':32,'building district':32,'manzanas de edificios':32,
    'park':31,'parque local':1,'parque de barrio':26,'parque pequeno':27,
    'zona infantil':7,'parque de ninos':7,'zona deportiva':11,'polideportivo':11,
    'colegio':14,'escuela':14,'urbanizacion':25,'barrio residencial':25,
    'parque infantil':7,'parque de juegos':7,'zona de juegos':7,'play area':7,
    'playground':7,'aire de jeux':7,'terrain de jeux':7,'spielplatz':7,
    'parco giochi':7,'parque de diversoes':7,'parque de diversões':7,
    'speeltuin':7,'plac zabaw':7,'dzieciniec':7,
    'carretera':8,'calle':8,'road':8,'street':8,'road design':8,
    'roadway':8,'route':8,'chaussee':8,'straße':8,'strasse':8,'strada':8,
    'rua':8,'estrada':8,'weg':8,'straat':8,'droga':8,
    'parque fluvial':0,'riverside park':0,'river park':0,'parc fluvial':0,
    'parco fluviale':0,'parque ribeirinho':0,
    'parque':31,'city park':31,'public park':31,'parc urbain':31,
    'stadtpark':1,'parco urbano':31,'parque urbano':31,'stadspark':1,
    'hospital':9,'hospital campus':9,'hôpital':9,'hopital':9,'krankenhaus':9,
    'ospedale':9,'centro hospitalar':9,'ziekenhuis':9,'szpital':9,
    'botanic garden':10,'botanical garden':10,'jardin botanico':10,'jardín botánico':10,
    'jardin botanique':10,'botanischer garten':10,'giardino botanico':10,'botanische tuin':10,
    'sports park':11,'sports complex':11,'parque deportivo':11,'parque de deportes':11,
    'parc sportif':11,'sportpark':11,'sportzentrum':11,'centro deportivo':11,
    'community garden':12,'allotment garden':12,'huerto comunitario':12,'huerto urbano':12,
    'jardin partagé':12,'jardin partage':12,'gemeinschaftsgarten':12,'orto urbano':12,
    'civic square':13,'public square':13,'town square':13,'plaza civica':13,
    'plaza cívica':13,'plaza mayor':13,'place publique':13,'stadtplatz':13,'piazza':13,
    'school campus':14,'schoolyard':14,'school grounds':14,'patio escolar':14,
    'campus escolar':14,'cour d ecole':14,'schulhof':14,'schulcampus':14,
    'waterfront promenade':15,'seaside promenade':15,'paseo maritimo':15,'paseo marítimo':15,
    'paseo costero':15,'promenade du front de mer':15,'uferpromenade':15,'lungomare':15,
    'rain garden':16,'jardin de lluvia':16,'jardin pluvial':16,'jardin de pluie':16,
    'regen tuin':16,'regentuin':16,'bioswale garden':16,
    'skate park':17,'skatepark':17,'parque de skate':17,'parque de patinaje':17,
    'parc de skate':17,'skateanlage':17,'skatepark design':17,
    'dog park':18,'dog run':18,'parque canino':18,'parque para perros':18,
    'parc à chiens':18,'parc pour chiens':18,'hundepark':18,'area cani':18,
    'woodland trail':19,'forest trail':19,'hiking trail':19,'sendero forestal':19,
    'sendero del bosque':19,'sentier forestier':19,'waldweg':19,'sentiero boschivo':19,
    'beach park':20,'beachfront park':20,'beach recreation':20,'parque de playa':20,
    'parque costero':20,'parc de plage':20,'strandpark':20,
    'festival grounds':21,'festival park':21,'event park':21,'parque de eventos':21,
    'recinto ferial':21,'parc evenementiel':21,'parc événementiel':21,'eventwiese':21,
    'university campus':22,'campus universitario':22,'campus university':22,
    'campus universitaire':22,'universitätscampus':22,
    'community centre campus':23,'community center campus':23,
    'campus de centro comunitario':23,'community hub campus':23,
    'commercial district':24,'shopping district':24,'shopping street':24,
    'distrito comercial':24,'calle comercial':24,'quartier commercial':24,
    'residential neighbourhood':25,'residential neighborhood':25,'housing estate':25,
    'barrio residencial':25,'urbanizacion':25,'urbanización':25,'quartier residentiel':25,
    'neighbourhood park':26,'neighborhood park':26,'parque de barrio':26,
    'parque vecinal':26,'parc de quartier':26,'nachbarschaftspark':26,
    'pocket park':27,'mini park':27,'tiny urban park':27,'parque de bolsillo':27,
    'parque pequeño':27,'parc de poche':27,
    'nature reserve':28,'nature park':28,'natural reserve':28,'parque natural':28,
    'reserva natural':28,'réserve naturelle':28,'naturschutzgebiet':28,
    'memorial garden':29,'remembrance garden':29,'jardín conmemorativo':29,
    'jardin conmemorativo':29,'jardin du souvenir':29,'gedenkpark':29,
    'adventure park':30,'outdoor adventure park':30,'parque de aventura':30,
    'parc aventure':30,'abenteuerpark':30,
    'urban park':31,'city green':31,'parque urbano moderno':31,
    'parc urbain moderne':31,'stadtgrün':31
}
ITEM_ALIASES={
    'carretera':'asphalt','calle':'asphalt','asfalto':'asphalt','calzada':'asphalt',
    'carril bici':'cycle','carril para bicicletas':'cycle','acera':'tarmac',
    'paso de peatones':'crosswalk','cruce peatonal':'crosswalk',
    'columpio':'swing','tobogan':'slide','estructura de escalada':'climbing_frame',
    'balancin':'seesaw','tiovivo':'carousel','parada de autobus':'bus_stop',
    'semaforo':'traffic_light','mediana':'median','glorieta':'roundabout',
    'parque infantil':'juegos','zona de juegos':'juegos','banco':'banco',
    'fuente':'fountain','arbol':'arbol','arboles':'arbol','camino':'camino',
    'sendero':'trail','estanque':'estanque','jardin de lluvia':'rain_garden',
    'trees':'arbol','tree':'arbol','arboles':'arbol','arbol':'arbol',
    'bäume':'arbol','baume':'arbol','baum':'arbol','arbres':'arbol','arbre':'arbol',
    'alberi':'arbol','albero':'arbol','arvores':'arbol','árvores':'arbol',
    'bomen':'arbol','boom':'arbol','drzewa':'arbol','drzewo':'arbol',
    'bench':'banco','benches':'banco','bank':'banco','banc':'banco',
    'panchina':'banco','banco':'banco','bankje':'banco','lawka':'banco',
    'path':'camino','walkway':'camino','footpath':'camino','chemin':'camino',
    'sentier':'trail','weg':'camino','pad':'camino','camino':'camino',
    'pond':'estanque','lake':'estanque','teich':'estanque','étang':'estanque',
    'etang':'estanque','laghetto':'estanque','lago':'estanque','vijver':'estanque',
    'playground':'juegos','play area':'juegos','aire de jeux':'juegos',
    'spielplatz':'juegos','parco giochi':'juegos','speeltuin':'juegos',
    'road':'asphalt','street':'asphalt','strasse':'asphalt','straße':'asphalt',
    'route':'asphalt','strada':'asphalt','rua':'asphalt','estrada':'asphalt',
    'weg':'asphalt','straat':'asphalt',
    'sidewalk':'tarmac','pavement':'tarmac','trottoir':'tarmac','gehweg':'tarmac',
    'acera':'tarmac','trottoio':'tarmac','voetpad':'tarmac',
    'bike lane':'cycle','cycle lane':'cycle','piste cyclable':'cycle',
    'radweg':'cycle','pista ciclabile':'cycle','ciclovia':'cycle','fietspad':'cycle',
    'swing':'swing','balancoire':'swing','balançoire':'swing','schaukel':'swing',
    'altalena':'swing','balanco':'swing','balanço':'swing','schommel':'swing',
    'slide':'slide','sliding board':'slide','rutsche':'slide','scivolo':'slide',
    'escorrega':'slide','glijbaan':'slide',
    'seesaw':'seesaw','teeter-totter':'seesaw','wippe':'seesaw','bascula':'seesaw',
    'balanciere':'seesaw','wip':'seesaw',
    'carousel':'carousel','merry-go-round':'carousel','karussell':'carousel',
    'carrousel':'carousel','giostra':'carousel','carrossel':'carousel',
    'crosswalk':'crosswalk','zebra crossing':'crosswalk','passage pieton':'crosswalk',
    'zebrastreifen':'crosswalk','attraversamento pedonale':'crosswalk',
    'passadeira':'crosswalk','zebrapad':'crosswalk',
    'bus stop':'bus_stop','arret de bus':'bus_stop','bushaltestelle':'bus_stop',
    'fermata autobus':'bus_stop','parada de autobus':'bus_stop','bushalte':'bus_stop',
    'traffic light':'traffic_light','traffic signal':'traffic_light',
    'feu de circulation':'traffic_light','ampel':'traffic_light','semaforo':'traffic_light',
    'stoplicht':'traffic_light',
    'hospital':'hospital_building','hôpital':'hospital_building','hopital':'hospital_building',
    'krankenhaus':'hospital_building','ospedale':'hospital_building',
    'parking lot':'parking_lot','car park':'parking_lot','parking area':'parking_lot',
    'aparcamiento':'parking_lot','parking':'parking_lot','parkplatz':'parking_lot',
    'emergency entrance':'emergency_entry','entrada de urgencias':'emergency_entry',
    'ambulance entrance':'emergency_entry','notaufnahme':'emergency_entry',
    'ambulance bay':'ambulance_bay','ambulance area':'ambulance_bay',
    'drop-off':'dropoff','patient drop-off':'dropoff','zona de bajada':'dropoff',
    'healing garden':'medical_garden','jardin terapeutico':'medical_garden',
    'hospital garden':'medical_garden','tuin':'medical_garden',
    'accessible space':'accessible_parking','accessible parking':'accessible_parking',
    'wayfinding sign':'wayfinding_sign','direction sign':'wayfinding_sign',
    'bike parking':'bike_parking','parking for bicycles':'bike_parking',
    'greenhouse':'greenhouse','glasshouse':'greenhouse','invernadero':'greenhouse',
    'huerto':'raised_bed','raised bed':'raised_bed','flower bed':'raised_bed',
    'football pitch':'football_pitch','soccer field':'football_pitch','campo de futbol':'football_pitch',
    'basketball court':'basketball_court','court de basket':'basketball_court',
    'tennis court':'tennis_court','pista de tenis':'tennis_court',
    'running track':'sports_track','athletics track':'sports_track',
    'school building':'school_building','escuela':'school_building','colegio':'school_building',
    'stage':'stage','outdoor stage':'stage','escenario':'stage',
    'skate bowl':'skate_bowl','pump track':'pump_track',
    'dog agility':'dog_agility','agility equipment':'dog_agility',
    'event tent':'event_tent','festival tent':'event_tent',
    'beach umbrella':'beach_umbrella','parasol':'beach_umbrella',
    'library':'library_building','biblioteca':'library_building','bibliothèque':'library_building',
    'community centre':'community_center','community center':'community_center',
    'centro comunitario':'community_center','community hall':'community_center',
    'cafe':'cafe_building','café':'cafe_building','cafeteria':'cafe_building',
    'cafetería':'cafe_building','coffee shop':'cafe_building',
    'pavilion':'pavilion','pabellon':'pavilion','pabellón':'pavilion','pavillon':'pavilion',
    'public toilet':'public_toilet','restroom':'public_toilet','toilets':'public_toilet',
    'aseos':'public_toilet','baño público':'public_toilet','baño publico':'public_toilet',
    'museum':'museum_building','museo':'museum_building','musée':'museum_building',
    'sports hall':'sports_hall','gymnasium':'sports_hall','pabellon deportivo':'sports_hall',
    'pabellón deportivo':'sports_hall','sports centre':'sports_hall',
    'office building':'office_building','offices':'office_building',
    'edificio de oficinas':'office_building','bloque de oficinas':'office_building',
    'residential block':'residential_block','apartment block':'residential_block',
    'apartments':'residential_block','bloque de viviendas':'residential_block',
    'fire station':'fire_station','firehouse':'fire_station','estacion de bomberos':'fire_station',
    'estación de bomberos':'fire_station','police station':'police_station',
    'comisaria':'police_station','comisaría':'police_station',
    'transit station':'transit_station','train station':'transit_station',
    'bus terminal':'transit_station','estacion de tren':'transit_station',
    'estación de tren':'transit_station','gare':'transit_station','bahnhof':'transit_station',
    'retail building':'retail_building','shop':'retail_building','store':'retail_building',
    'tienda':'retail_building','commercial building':'retail_building',
    'restaurant':'restaurant','restaurante':'restaurant','restaurant building':'restaurant',
    'university building':'university_building','university':'university_building',
    'edificio universitario':'university_building','facultad':'university_building',
    'memorial':'memorial','monument':'memorial','monumento':'memorial','memorial monument':'memorial',
    'observation deck':'observation_deck','viewing platform':'observation_deck',
    'bird hide':'observation_deck','observatorio':'observation_deck',
    'rope course':'rope_course','ropes course':'rope_course','curso de cuerdas':'rope_course',
    'nature play':'nature_play','natural play area':'nature_play','juego natural':'nature_play'
}

def resolve_item(value):
    normalized=plain(str(value))
    for key,item in ITEMS.items():
        if plain(item[0])==normalized or plain(key.replace('_',' '))==normalized:
            return key
    return next((key for alias,key in ITEM_ALIASES.items() if plain(alias)==normalized),None)

def resolve_preset(value):
    normalized=plain(str(value))
    for index,name in enumerate(PRESETS):
        if plain(name)==normalized:
            return index
    return next((index for alias,index in PRESET_ALIASES.items() if plain(alias)==normalized),None)

def plain(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c))

def parts(g):
    if g.isEmpty():
        return []
    if g.type()==W.GeometryType.PolygonGeometry:
        return g.asGeometryCollection() if g.isMultipart() else [g]
    if W.flatType(g.wkbType())==W.Type.GeometryCollection:
        return [p for child in g.asGeometryCollection() for p in parts(child)]
    return []

def area(points):
    return G.fromPolygonXY([points+[points[0]]])

def ellipse(p,w,h):
    return area([P(p.x()+w/2*math.cos(i*math.pi/48),p.y()+h/2*math.sin(i*math.pi/48)) for i in range(96)])

def box(p,w,h):
    return area([P(p.x()+i*w/2,p.y()+j*h/2) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]])

def axis_frame(axis,distance):
    length=axis.length()
    center=axis.interpolate(distance).asPoint()
    before=axis.interpolate(max(0,distance-1)).asPoint()
    after=axis.interpolate(min(length,distance+1)).asPoint()
    dx,dy=after.x()-before.x(),after.y()-before.y()
    magnitude=math.hypot(dx,dy)
    if magnitude<1e-8:
        raise ValueError('Unable to orient a feature along this route.')
    ux,uy=dx/magnitude,dy/magnitude
    return center,ux,uy,-uy,ux

def oriented_box(center,ux,uy,vx,vy,length,width,offset=0):
    cx=center.x()+vx*offset
    cy=center.y()+vy*offset
    return area([
        P(cx-ux*length/2-vx*width/2,cy-uy*length/2-vy*width/2),
        P(cx+ux*length/2-vx*width/2,cy+uy*length/2-vy*width/2),
        P(cx+ux*length/2+vx*width/2,cy+uy*length/2+vy*width/2),
        P(cx-ux*length/2+vx*width/2,cy-uy*length/2+vy*width/2)
    ])

def building_footprint(kind,center,width,length,angle=0):
    width=max(.5,width)
    length=max(.5,length)
    if kind=='residential_block':
        footprint=box(center,width,length)
        courtyard=box(center,width*.34,length*.48)
        geometry=footprint.difference(courtyard)
    elif kind=='hospital_building':
        core=box(center,width*.42,length)
        crossbar=box(center,width,length*.32)
        geometry=G.unaryUnion([core,crossbar])
    elif kind in ('school_building','university_building','library_building',
                  'community_center','museum_building'):
        rear=box(P(center.x(),center.y()+length*.28),width,length*.3)
        left=box(P(center.x()-width*.36,center.y()-length*.05),width*.28,length*.68)
        right=box(P(center.x()+width*.36,center.y()-length*.05),width*.28,length*.68)
        geometry=G.unaryUnion([rear,left,right])
    elif kind in ('fire_station','police_station','transit_station'):
        terminal=box(P(center.x(),center.y()+length*.16),width,length*.52)
        forecourt=box(P(center.x(),center.y()-length*.28),width*.76,length*.25)
        geometry=G.unaryUnion([terminal,forecourt])
    elif kind=='sports_hall':
        main=box(center,width,length*.76)
        wing=box(P(center.x()+width*.3,center.y()-length*.27),width*.4,length*.24)
        geometry=G.unaryUnion([main,wing])
    elif kind=='office_building':
        main=box(center,width*.72,length)
        wing=box(P(center.x()+width*.31,center.y()+length*.18),width*.38,length*.42)
        geometry=G.unaryUnion([main,wing])
    elif kind=='greenhouse':
        bays=[box(P(center.x()+width*offset,center.y()),width*.42,length*.96)
              for offset in (-.29,0,.29)]
        geometry=G.unaryUnion(bays)
    elif kind=='clinic_building':
        main=box(center,width*.72,length)
        wing=box(P(center.x()+width*.28,center.y()+length*.18),width*.44,length*.36)
        geometry=G.unaryUnion([main,wing])
    elif kind=='cafe_building':
        main=box(center,width*.7,length*.72)
        wing=box(P(center.x()+width*.22,center.y()+length*.12),width*.3,length*.58)
        geometry=G.unaryUnion([main,wing])
    elif kind=='restaurant':
        rear=box(P(center.x(),center.y()+length*.3),width,length*.32)
        left=box(P(center.x()-width*.36,center.y()-length*.05),width*.28,length*.7)
        geometry=G.unaryUnion([rear,left])
    elif kind=='retail_building':
        main=box(center,width*.82,length*.78)
        storefront=box(P(center.x(),center.y()-length*.38),width,length*.22)
        geometry=G.unaryUnion([main,storefront])
    elif kind=='public_toilet':
        core=box(center,width,length*.7)
        entry=box(P(center.x(),center.y()-length*.38),width*.58,length*.24)
        geometry=G.unaryUnion([core,entry])
    elif kind=='pavilion':
        geometry=area([
            P(center.x()+width*.5*math.cos(step*math.pi/3),
              center.y()+length*.5*math.sin(step*math.pi/3))
            for step in range(6)
        ])
    else:
        main=box(center,width*.78,length*.78)
        entry=box(P(center.x(),center.y()-length*.4),width*.34,length*.22)
        geometry=G.unaryUnion([main,entry])
    if angle:
        geometry.rotate(angle,center)
    return geometry if geometry.isGeosValid() else geometry.makeValid()

def validate_building_overlaps(rows):
    buildings=[(kind,geometry) for kind,geometry,_,_ in rows if kind in BUILDING_TYPES]
    for index,(kind,geometry) in enumerate(buildings):
        for other_kind,other in buildings[index+1:]:
            if not geometry.boundingBox().intersects(other.boundingBox()):
                continue
            overlap=geometry.intersection(other).area()
            if overlap>max(.25,min(geometry.area(),other.area())*.015):
                raise ValueError(
                    f'{ITEMS[kind][0]} overlaps {ITEMS[other_kind][0]}. '
                    'Move one building or choose a different area.'
                )

def scale_footprint(geometry,center,factor):
    def scale_rings(rings):
        return [[P(center.x()+(point.x()-center.x())*factor,
                   center.y()+(point.y()-center.y())*factor)
                 for point in ring] for ring in rings]
    polygons=[scale_rings(part.asPolygon()) for part in parts(geometry)]
    if geometry.isMultipart():
        return G.fromMultiPolygonXY(polygons)
    return G.fromPolygonXY(polygons[0]) if polygons else G()

def union(rows):
    polygons=[geometry for _,geometry,_,_ in rows if geometry.type()==W.GeometryType.PolygonGeometry]
    return G.unaryUnion(polygons) if polygons else G()

def outside_site(rows,boundary):
    """Keep features outside a redesigned site, trimming the ones that cross it."""
    if boundary is None:
        return list(rows)
    kept=[]
    for key,geometry,width,axis in rows:
        if not geometry.intersects(boundary):
            kept.append((key,geometry,width,axis))
        elif geometry.type()==W.GeometryType.PolygonGeometry:
            remainder=parts(geometry.difference(boundary))
            if remainder:
                if photo_key(key):
                    for piece in remainder:
                        kept.append((key,piece,width,subframe(geometry,axis,piece)))
                    continue
                outside_axis=axis.difference(boundary) if axis is not None else None
                if outside_axis is not None and outside_axis.isEmpty():
                    outside_axis=None
                kept.append((key,G.unaryUnion(remainder),width,outside_axis))
    return kept


def shape(kind,points,width,length,spacing,count,angle,mask=None,seed=1):
    if not points:
        raise ValueError('Choose a location.')
    p=points[0]
    axis=None
    rng=random.Random(seed)  # nosec B311 - deterministic visual layout, not cryptography
    mode=ITEMS[kind][2]
    if mode=='line':
        if len(points)<2 or G.fromPolylineXY(points).length()<0.1:
            raise ValueError('Pick two distinct points.')
        axis=G.fromPolylineXY(points)
        if kind=='rio' and len(points)==2:
            q=points[-1]
            dx,dy=q.x()-p.x(),q.y()-p.y()
            curve=[]
            for i in range(101):
                t=i/100
                bend=.055*math.sin(2*math.pi*t)*(-1 if seed%2 else 1)
                curve.append(P(p.x()+t*dx-bend*dy,p.y()+t*dy+bend*dx))
            axis=G.fromPolylineXY(curve)
        if kind=='fila':
            n=min(500,1+int(axis.length()/spacing))
            return [(kind,axis.interpolate(i*spacing),width,None) for i in range(n)]
        geom=axis.buffer(width/2,12)
    elif kind=='grupo':
        return [(kind,G.fromPointXY(P(p.x()+rng.gauss(0,spacing),p.y()+rng.gauss(0,spacing))),width,None) for i in range(count)]
    elif mode=='point':
        geom=G.fromPointXY(p)
    elif kind=='rejilla':
        boundary=mask if mask is not None else box(p,width,length)
        return trees(boundary,spacing,500,seed,True)
    elif kind in BUILDING_TYPES:
        geom=G(mask) if mask is not None else building_footprint(kind,p,width,length,angle)
    elif mask is not None:
        geom=G(mask)
    elif kind in ('circulo','estanque','isla','helipad'):
        geom=ellipse(p,width,width if kind in ('circulo','helipad') else length)
    else:
        geom=box(p,width,length)
    if angle and mode=='area' and mask is None and kind not in BUILDING_TYPES:
        geom.rotate(angle,p)
    return [(kind,geom,width,axis)]

def trees(boundary,spacing,count,seed,grid=False):
    rng=random.Random(seed)  # nosec B311 - deterministic visual layout, not cryptography
    b=boundary.boundingBox()
    rows=[]
    if grid:
        # Keep the grid bounded on large and narrow sites.
        spacing=max(spacing,math.sqrt(b.width()*b.height()/8000),b.width()/8000,b.height()/8000)

    for i in range(10000 if grid else 3000):
        if grid:
            cols=max(1,int(b.width()/spacing))
            x=b.xMinimum()+(i%cols+.5)*min(spacing,b.width())
            y=b.yMinimum()+(i//cols+.5)*min(spacing,b.height())
            if y>b.yMaximum(): break
        else:
            x=rng.uniform(b.xMinimum(),b.xMaximum())
            y=rng.uniform(b.yMinimum(),b.yMaximum())
        pt=G.fromPointXY(P(x,y))
        if boundary.contains(pt) and (grid or all(pt.distance(r[1])>=spacing for r in rows)):
            rows.append(('arbol',pt,min(6,spacing*.8),None))
            if len(rows)>=count: break
    if not rows and not boundary.isEmpty():
        point=boundary.pointOnSurface()
        if not point.isEmpty():
            rows.append(('arbol',point,min(6,spacing*.8),None))
    return rows

def extend_route(curve,site):
    points=curve.asPolyline()
    span=site.boundingBox().width()+site.boundingBox().height()
    for i,j in [(0,1),(-1,-2)]:
        tip,adjacent=points[i],points[j]
        length=tip.distance(adjacent)
        if length<1e-8: continue
        dx=(tip.x()-adjacent.x())/length
        dy=(tip.y()-adjacent.y())/length
        low,high=0,span
        for _ in range(20):
            mid=(low+high)*.5
            candidate=P(tip.x()+dx*mid,tip.y()+dy*mid)
            if site.contains(G.fromPolylineXY([tip,candidate])):
                low=mid
            else:
                high=mid
        points[i]=P(tip.x()+dx*low,tip.y()+dy*low)
    return G.fromPolylineXY(points)

def site_axis(site):
    """Trace a long route through the interior, penalizing edges and narrow gaps."""
    import heapq
    bounds=site.boundingBox()
    cell=max(bounds.width(),bounds.height())/76
    origin=site.pointOnSurface().asPoint()
    nodes={}
    clearance={}
    engine=G.createGeometryEngine(site.constGet())
    engine.prepareGeometry()
    for i in range(-76,77):
        x=origin.x()+i*cell
        if not bounds.xMinimum()<x<bounds.xMaximum(): continue
        for j in range(-76,77):
            y=origin.y()+j*cell
            if not bounds.yMinimum()<y<bounds.yMaximum(): continue
            p=P(x,y)
            pt=G.fromPointXY(p)
            if engine.contains(pt.constGet()):
                nodes[i,j]=p
                clearance[i,j]=math.sqrt(site.closestSegmentWithContext(p)[0])
    if len(nodes)<3:
        rectangle=site.orientedMinimumBoundingBox()[0].asPolygon()[0]
        if len(rectangle)>=4:
            def middle(a,b):
                return P((a.x()+b.x())/2,(a.y()+b.y())/2)
            if rectangle[0].distance(rectangle[1])<rectangle[1].distance(rectangle[2]):
                ends=[middle(rectangle[0],rectangle[1]),middle(rectangle[2],rectangle[3])]
            else:
                ends=[middle(rectangle[1],rectangle[2]),middle(rectangle[3],rectangle[0])]
            cut=G.fromPolylineXY(ends).intersection(site)
            segments=cut.asGeometryCollection() if cut.isMultipart() else [cut]
            routes=[line for line in segments if line.type()==W.GeometryType.LineGeometry and line.length()>0]
            if routes:
                return max(routes,key=lambda line:line.length())
        raise ValueError('This site is too thin for an automatic route. Draw an axis inside it.')
    center=max(nodes,key=clearance.get)
    radius=clearance[center]
    def sweep(first,weighted=False):
        queue=[(0,first)]
        costs={first:0}
        prev={}
        while queue:
            cost,u=heapq.heappop(queue)
            if cost>costs[u]: continue
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                v=(u[0]+dx,u[1]+dy)
                if v not in nodes: continue
                length=math.hypot(dx,dy)
                d=min(clearance[u],clearance[v])
                new=cost+length*(1+(radius/(d+cell))**2 if weighted else 1)
                if new>=costs.get(v,float('inf')): continue
                if d<cell*1.5:
                    edge=G.fromPolylineXY([nodes[u],nodes[v]])
                    if not engine.contains(edge.constGet()): continue
                costs[v]=new
                prev[v]=u
                heapq.heappush(queue,(new,v))
        far=max(costs,key=lambda k:costs[k]*cell+1.6*clearance[k])
        return far,prev
    a,_=sweep(center)
    b,_=sweep(a)
    if a==b:
        a=max(nodes,key=lambda k:nodes[k].distance(nodes[center]))
        b=center
    _,prev=sweep(a,True)
    route=[nodes[b]]
    while b!=a:
        if b not in prev: raise ValueError('Draw an axis through this narrow site.')
        b=prev[b]
        route.append(nodes[b])
    raw=G.fromPolylineXY(route)
    for tolerance in (max(cell,radius*.35),cell*.9,cell*.4):
        curve=raw.simplify(tolerance).smooth(3,.25)
        if curve.length()>0 and site.contains(curve): return extend_route(curve,site)
    return extend_route(raw,site)

def cross_section(axis,site,reach):
    """Find a transverse crossing with room on both banks."""
    for fraction in (.5,.4,.6,.3,.7,.2,.8):
        t=fraction*axis.length()
        at=axis.interpolate(t).asPoint()
        angle=axis.interpolateAngle(t)
        dx,dy=math.cos(angle)*reach,-math.sin(angle)*reach
        line=G.fromPolylineXY([P(at.x()-dx,at.y()-dy),P(at.x()+dx,at.y()+dy)])
        if site.contains(line): return line
    return None

def park(boundary,style,seed,count,spacing,river_width=None,path_width=None,anchors=None,road_width=None):
    if boundary is None or boundary.isEmpty() or boundary.area()<=0:
        raise ValueError('Select a polygon with an area.')
    if style==32:
        from .sites import building_district
        return building_district(boundary,'edificio',seed=seed,spacing=spacing)
    from .facilities import activity_outline,equip_playground,protect_surfaces
    rows=[]
    def add(kind,g,width=0,axis=None):
        if kind in BUILDING_TYPES:
            original_center=g.centroid().asPoint()
            centers=None
            for factor in (1,.9,.8,.7,.6,.5):
                scaled=scale_footprint(g,original_center,factor)
                candidate=G(scaled)
                if building_fits(candidate):
                    rows.append((kind,candidate,width,axis))
                    return
                if centers is None:
                    bounds=boundary.boundingBox()
                    centers=[point]
                    for x_step in range(1,8):
                        x=bounds.xMinimum()+bounds.width()*x_step/8
                        for y_step in range(1,8):
                            y=bounds.yMinimum()+bounds.height()*y_step/8
                            location=P(x,y)
                            if boundary.contains(G.fromPointXY(location)):
                                centers.append(location)
                    centers.sort(key=lambda location:math.hypot(
                        location.x()-original_center.x(),location.y()-original_center.y()))
                for location in centers:
                    candidate=G(scaled)
                    candidate.translate(location.x()-original_center.x(),
                                        location.y()-original_center.y())
                    if building_fits(candidate):
                        rows.append((kind,candidate,width,axis))
                        return
            raise ValueError(
                f'{ITEMS[kind][0]} cannot fit as a complete, separate building in this area. '
                'Try a larger or less irregular area.'
            )
        pieces=parts(g.intersection(boundary))
        if pieces:
            rows.append((kind,G.unaryUnion(pieces),width,axis))
    def building_fits(candidate):
        return (not candidate.isEmpty() and candidate.area()>0 and
                boundary.contains(candidate) and
                not any(old_kind in BUILDING_TYPES and old.distance(candidate)<1.5
                        for old_kind,old,_,_ in rows))
    def point_item(kind,location,width):
        feature=G.fromPointXY(location)
        if boundary.contains(feature):
            rows.append((kind,feature,width,None))
    center,radius=boundary.poleOfInaccessibility(.1)
    point=center.asPoint()
    path_width=path_width if path_width is not None else min(3,radius*.18)
    automatic_river=river_width is None
    river_width=river_width if river_width is not None else min(12,radius*.65)
    if style!=4:
        axis=G.fromPolylineXY(anchors) if anchors else site_axis(boundary)
        if not boundary.intersects(axis):
            raise ValueError('The axis misses this area. Clear the axis and retry.')
    if style==0:
        if river_width/2+path_width>=radius:
            raise ValueError('River and paths do not fit. Reduce river width in the prompt.')
        offset=river_width/2+path_width/2+min(radius*.14,6)
        crossing=cross_section(axis,boundary,offset+path_width*.25)
        if crossing is None and automatic_river:
            river_width=min(river_width,radius*.32)
            offset=river_width/2+path_width*.55
            crossing=cross_section(axis,boundary,offset+path_width*.25)
        if crossing is None and not automatic_river:
            raise ValueError('No room for a bridge. Reduce river width or draw an axis.')
        add('rio',axis.buffer(river_width/2,12),river_width,axis)
        paths=[axis.offsetCurve(sign*offset,12,G.JoinStyleRound,2) for sign in (-1,1)]
        paths=[walk for walk in paths if not walk.isEmpty()]
        if crossing is not None:
            paths.append(crossing)
            add('puente',crossing.buffer(path_width*.56,8),path_width*1.12,crossing)
        if paths:
            walk=G.unaryUnion(paths)
            add('camino',walk.buffer(path_width/2,10),path_width,walk)
    elif style==4:
        inset_ratio=.27+.015*(seed%4)
        pond_ratio=.49+.02*(seed%4)
        inset=boundary.buffer(-radius*inset_ratio,12)
        pond=boundary.buffer(-radius*pond_ratio,12)
        add('estanque',pond)
        rings=[part.asPolygon()[0] for part in parts(inset)]
        if rings:
            loop=G.fromMultiPolylineXY(rings)
            add('camino',loop.buffer(path_width/2,10),path_width,loop)
    elif 10<=style<=31:
        midpoint,ux,uy,vx,vy=axis_frame(axis,axis.length()*.5)
        side=-1 if seed%2 else 1
        heading=math.degrees(math.atan2(uy,ux))
        def building_box(kind,center,length,width,offset=0):
            location=P(center.x()+vx*offset,center.y()+vy*offset)
            return building_footprint(kind,location,length,width,heading)
        if style==10:
            outer=ellipse(point,radius*1.38,radius*1.02)
            loop=G.fromPolylineXY(outer.asPolygon()[0])
            add('camino',loop.buffer(path_width/2,10),path_width,loop)
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            greenhouse=building_box('greenhouse',point,
                                    min(axis.length()*.34,radius*1.05),radius*.3,radius*.43)
            add('greenhouse',greenhouse)
            for along in (-.38,.38):
                for across in (-.43,.43):
                    bed_center=P(point.x()+ux*radius*along+vx*radius*across,
                                 point.y()+uy*radius*along+vy*radius*across)
                    add('raised_bed',oriented_box(bed_center,ux,uy,vx,vy,
                                                   radius*.27,radius*.2))
            point_item('fountain',P(point.x()-vx*radius*.55,
                                    point.y()-vy*radius*.55),min(5,radius*.14))
        elif style==11:
            from .facilities import sports
            sports(boundary,point,radius,axis,path_width,add,point_item)
        elif style==12:
            cross=G.fromPolylineXY([
                P(midpoint.x()-vx*radius*.72,midpoint.y()-vy*radius*.72),
                P(midpoint.x()+vx*radius*.72,midpoint.y()+vy*radius*.72)
            ])
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            add('camino',cross.buffer(path_width/2,10),path_width,cross)
            for along in (-.36,0,.36):
                for across in (-.34,.34):
                    bed_center=P(point.x()+ux*radius*along+vx*radius*across,
                                 point.y()+uy*radius*along+vy*radius*across)
                    add('raised_bed',oriented_box(bed_center,ux,uy,vx,vy,
                                                   radius*.27,radius*.23))
            point_item('compost_bin',P(point.x()+ux*radius*.72+vx*radius*.57,
                                       point.y()+uy*radius*.72+vy*radius*.57),2)
            point_item('picnic',P(point.x()-ux*radius*.7-vx*radius*.55,
                                  point.y()-uy*radius*.7-vy*radius*.55),3)
        elif style==13:
            square=oriented_box(point,ux,uy,vx,vy,
                                min(axis.length()*.68,radius*2.1),radius*1.18)
            add('pavers',square)
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            point_item('fountain',point,min(5,radius*.14))
            for along,across in ((-.68,-.52),(.68,-.52),(-.68,.52),(.68,.52)):
                location=P(point.x()+ux*radius*along+vx*radius*across,
                           point.y()+uy*radius*along+vy*radius*across)
                point_item('flowerpot',location,min(3,radius*.1))
                point_item('bollard',P(location.x()+ux*radius*.12,
                                       location.y()+uy*radius*.12),.65)
        elif style==14:
            school_center=P(point.x()+vx*radius*.48,point.y()+vy*radius*.48)
            school=building_box('school_building',school_center,
                                min(axis.length()*.42,radius*1.35),radius*.36)
            add('school_building',school)
            courtyard=oriented_box(point,ux,uy,vx,vy,
                                   min(axis.length()*.40,radius*1.12),radius*.21,radius*.16)
            add('pavers',courtyard.difference(rows[-1][1]))
            field_center=P(point.x()-vx*radius*.48,point.y()-vy*radius*.48)
            field=oriented_box(field_center,ux,uy,vx,vy,
                               min(axis.length()*.48,radius*1.4),radius*.38)
            add('sports_turf',field)
            play_center=P(point.x()+ux*radius*.52-vx*radius*.42,
                           point.y()+uy*radius*.52-vy*radius*.42)
            add('juegos',activity_outline(play_center,radius*.34,radius*.25))
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for along in (-.3,.3):
                location=P(point.x()+ux*radius*along+vx*radius*.76,
                           point.y()+uy*radius*along+vy*radius*.76)
                point_item('bike_parking',location,3)
            dropoff=oriented_box(point,ux,uy,vx,vy,
                                 min(radius*.6,14),min(radius*.16,3),-radius*.78)
            add('dropoff',dropoff)
        elif style==15:
            water_center=P(midpoint.x()+vx*radius*.56,midpoint.y()+vy*radius*.56)
            water=oriented_box(water_center,ux,uy,vx,vy,
                               min(axis.length()*.84,radius*2.3),radius*.62)
            add('estanque',water)
            shore=axis.offsetCurve(radius*.25,10,G.JoinStyleRound,2)
            add('seawall',shore.buffer(.45,6),.9,shore)
            promenade=axis.offsetCurve(-radius*.08,10,G.JoinStyleRound,2)
            add('boardwalk',promenade.buffer(path_width/2,10),path_width,promenade)
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for fraction in (.25,.5,.75):
                at=axis.interpolate(axis.length()*fraction).asPoint()
                location=P(at.x()-vx*radius*.18,at.y()-vy*radius*.18)
                point_item('banco',location,2)
        elif style==16:
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for fraction in (.22,.5,.78):
                at=axis.interpolate(axis.length()*fraction).asPoint()
                for sign in (-1,1):
                    bed=oriented_box(at,ux,uy,vx,vy,
                                     min(axis.length()*.22,radius*.55),
                                     radius*.22,sign*radius*.38)
                    add('rain_garden',bed)
            swale=axis.offsetCurve(radius*.65,10,G.JoinStyleRound,2)
            add('drainage',swale.buffer(min(1.5,radius*.04),8),min(3,radius*.08),swale)
        elif style==17:
            skate_area=ellipse(point,radius*1.28,radius*.86)
            add('skate',skate_area)
            bowl=ellipse(point,radius*.38,radius*.27)
            add('skate_bowl',bowl)
            outer=ellipse(point,radius*.98,radius*.62)
            inner=ellipse(point,radius*.78,radius*.42)
            add('pump_track',outer.difference(inner))
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
        elif style==18:
            add('dog_run',ellipse(point,radius*1.38,radius*.98))
            fence=boundary.buffer(-.5,6).difference(boundary.buffer(-1.5,6))
            add('hedge',fence)
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for along,across in ((-.48,.42),(0,.48),(.48,.42),(-.42,-.45),(.42,-.45)):
                location=P(point.x()+ux*radius*along+vx*radius*across,
                           point.y()+uy*radius*along+vy*radius*across)
                point_item('dog_agility',location,3)
            point_item('fountain',P(point.x()-vx*radius*.12,
                                    point.y()-vy*radius*.12),min(4,radius*.12))
        elif style==19:
            outer=ellipse(point,radius*1.35,radius*.98)
            loop=G.fromPolylineXY(outer.asPolygon()[0])
            add('trail',loop.buffer(path_width/2,10),path_width,loop)
            add('trail',axis.buffer(path_width/2,10),path_width,axis)
            for sign in (-1,1):
                grove_center=P(point.x()+vx*radius*.53*sign,
                               point.y()+vy*radius*.53*sign)
                add('woodland',ellipse(grove_center,radius*.62,radius*.42))
        elif style==20:
            beach=ellipse(point,radius*1.36,radius*.94)
            add('beach',beach)
            water_center=P(point.x()+vx*radius*.45,point.y()+vy*radius*.45)
            add('estanque',ellipse(water_center,radius*.96,radius*.34))
            boardwalk=axis.offsetCurve(-radius*.34,10,G.JoinStyleRound,2)
            add('boardwalk',boardwalk.buffer(path_width/2,10),path_width,boardwalk)
            for along,across in ((-.55,-.25),(-.2,-.18),(.2,-.28),(.55,-.12)):
                location=P(point.x()+ux*radius*along+vx*radius*across,
                           point.y()+uy*radius*along+vy*radius*across)
                point_item('beach_umbrella',location,3)
                point_item('banco',P(location.x()+ux*radius*.1,
                                     location.y()+uy*radius*.1),2)
        elif style==21:
            lawn=ellipse(point,radius*1.35,radius*.9)
            add('sports_turf',lawn)
            stage_center=P(point.x()+vx*radius*.54,point.y()+vy*radius*.54)
            add('stage',oriented_box(stage_center,ux,uy,vx,vy,
                                     min(radius*.65,22),min(radius*.24,8)))
            outer=ellipse(P(point.x()-vx*radius*.38,point.y()-vy*radius*.38),
                          radius*.7,radius*.42)
            inner=ellipse(P(point.x()-vx*radius*.38,point.y()-vy*radius*.38),
                          radius*.5,radius*.27)
            add('amphitheater',outer.difference(inner))
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for along,across in ((-.55,.5),(.55,.5),(-.55,-.55),(.55,-.55)):
                location=P(point.x()+ux*radius*along+vx*radius*across,
                           point.y()+uy*radius*along+vy*radius*across)
                point_item('event_tent',location,5)
        elif style==22:
            add('plaza',ellipse(point,radius*.58,radius*.36))
            main_center=P(point.x()+vx*radius*.48*side,
                          point.y()+vy*radius*.48*side)
            add('university_building',building_box('university_building',main_center,
                                                    radius*.82,radius*.3))
            for along,across,kind in ((.43,-.4,'library_building'),
                                      (-.43,-.4,'sports_hall')):
                center=P(point.x()+ux*radius*along+vx*radius*across*side,
                         point.y()+uy*radius*along+vy*radius*across*side)
                add(kind,building_box(kind,center,radius*.46,radius*.27))
            cafe_center=P(point.x()-ux*radius*.68,
                          point.y()-uy*radius*.68)
            add('cafe_building',building_box('cafe_building',cafe_center,
                                             radius*.28,radius*.2))
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for along in (-.22,.22):
                point_item('bike_parking',
                           P(point.x()+ux*radius*along-vx*radius*.18*side,
                             point.y()+uy*radius*along-vy*radius*.18*side),3)
        elif style==23:
            add('plaza',ellipse(point,radius*.72,radius*.44))
            center=P(point.x()+vx*radius*.38*side,
                     point.y()+vy*radius*.38*side)
            add('community_center',building_box('community_center',center,
                                                 radius*.72,radius*.34))
            for along,across,kind in ((-.48,-.4,'library_building'),
                                      (.48,-.4,'cafe_building'),
                                      (0,.66,'pavilion')):
                building_center=P(point.x()+ux*radius*along+vx*radius*across*side,
                                  point.y()+uy*radius*along+vy*radius*across*side)
                add(kind,building_box(kind,building_center,radius*.32,radius*.22))
            toilet_center=P(point.x()+ux*radius*.68-vx*radius*.58*side,
                            point.y()+uy*radius*.68-vy*radius*.58*side)
            add('public_toilet',building_box('public_toilet',toilet_center,
                                             radius*.18,radius*.15))
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
        elif style==24:
            road_width=min(8,max(4,radius*.14))
            add('asphalt',axis.buffer(road_width/2,10),road_width,axis)
            for sign in (-1,1):
                sidewalk=axis.offsetCurve(sign*(road_width/2+1.5),10,G.JoinStyleRound,2)
                add('tarmac',sidewalk.buffer(1.2,8),2.4,sidewalk)
                for fraction,kind in ((.2,'retail_building'),(.5,'cafe_building'),
                                      (.8,'restaurant')):
                    at=axis.interpolate(axis.length()*fraction).asPoint()
                    center=P(at.x()+vx*sign*radius*.44,
                             at.y()+vy*sign*radius*.44)
                    add(kind,building_box(kind,center,radius*.33,radius*.26))
            point_item('bus_stop',P(midpoint.x()+vx*radius*.18,
                                    midpoint.y()+vy*radius*.18),3)
            point_item('streetlight',P(midpoint.x()-vx*radius*.2,
                                       midpoint.y()-vy*radius*.2),2)
        elif style==25:
            road_width=min(7,max(4,radius*.12))
            add('asphalt',axis.buffer(road_width/2,10),road_width,axis)
            for sign in (-1,1):
                sidewalk=axis.offsetCurve(sign*(road_width/2+1.3),10,G.JoinStyleRound,2)
                add('tarmac',sidewalk.buffer(1,8),2,sidewalk)
                for fraction in (.2,.5,.8):
                    at=axis.interpolate(axis.length()*fraction).asPoint()
                    center=P(at.x()+vx*sign*radius*.43,
                             at.y()+vy*sign*radius*.43)
                    add('residential_block',building_box('residential_block',center,
                                                          radius*.32,radius*.24))
            add('juegos',activity_outline(point,radius*.34,radius*.25))
            point_item('bike_parking',P(point.x()+vx*radius*.12,
                                        point.y()+vy*radius*.12),3)
        elif style==26:
            outer=ellipse(point,radius*1.27,radius*.91)
            loop=G.fromPolylineXY(outer.asPolygon()[0])
            add('camino',loop.buffer(path_width/2,10),path_width,loop)
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            play_center=P(point.x()+ux*radius*.3+vx*radius*.22*side,
                          point.y()+uy*radius*.3+vy*radius*.22*side)
            add('juegos',activity_outline(play_center,radius*.38,radius*.27))
            pavilion_center=P(point.x()-ux*radius*.42-vx*radius*.3*side,
                              point.y()-uy*radius*.42-vy*radius*.3*side)
            add('pavilion',building_box('pavilion',pavilion_center,
                                        radius*.3,radius*.22))
            for along,across in ((-.58,.52),(.58,.52),(-.58,-.52),(.58,-.52)):
                location=P(point.x()+ux*radius*along+vx*radius*across*side,
                           point.y()+uy*radius*along+vy*radius*across*side)
                point_item('picnic',location,3)
        elif style==27:
            square=oriented_box(point,ux,uy,vx,vy,radius*1.22,radius*.82)
            add('pavers',square)
            cross=G.fromPolylineXY([
                P(point.x()-ux*radius*.7,point.y()-uy*radius*.7),
                P(point.x()+ux*radius*.7,point.y()+uy*radius*.7)
            ])
            add('camino',cross.buffer(path_width/2,8),path_width,cross)
            point_item('fountain',point,min(5,radius*.18))
            cafe_center=P(point.x()+vx*radius*.36*side,
                          point.y()+vy*radius*.36*side)
            add('pavilion',building_box('pavilion',cafe_center,
                                        radius*.32,radius*.2))
            for along in (-.42,.42):
                point_item('flowerpot',
                           P(point.x()+ux*radius*along-vx*radius*.32*side,
                             point.y()+uy*radius*along-vy*radius*.32*side),2)
        elif style==28:
            pond_center=P(point.x()+vx*radius*.3*side,
                          point.y()+vy*radius*.3*side)
            add('estanque',ellipse(pond_center,radius*.84,radius*.48))
            boardwalk=axis.offsetCurve(-side*radius*.36,10,G.JoinStyleRound,2)
            add('boardwalk',boardwalk.buffer(path_width/2,10),path_width,boardwalk)
            outer=ellipse(point,radius*1.3,radius*.94)
            loop=G.fromPolylineXY(outer.asPolygon()[0])
            add('trail',loop.buffer(path_width/2,10),path_width,loop)
            grove=P(point.x()-vx*radius*.53*side,
                    point.y()-vy*radius*.53*side)
            add('woodland',ellipse(grove,radius*.62,radius*.42))
            deck_center=P(point.x()+ux*radius*.58-vx*radius*.4*side,
                          point.y()+uy*radius*.58-vy*radius*.4*side)
            add('observation_deck',oriented_box(deck_center,ux,uy,vx,vy,
                                                radius*.3,radius*.18))
            point_item('bird_hide',P(deck_center.x()+vx*radius*.18,
                                     deck_center.y()+vy*radius*.18),2)
        elif style==29:
            add('pavers',oriented_box(point,ux,uy,vx,vy,
                                      min(axis.length()*.72,radius*1.9),radius*.86))
            cross=G.fromPolylineXY([
                P(midpoint.x()-vx*radius*.62,midpoint.y()-vy*radius*.62),
                P(midpoint.x()+vx*radius*.62,midpoint.y()+vy*radius*.62)
            ])
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            add('camino',cross.buffer(path_width/2,10),path_width,cross)
            memorial_center=P(point.x()+vx*radius*.34*side,
                              point.y()+vy*radius*.34*side)
            add('memorial',oriented_box(memorial_center,ux,uy,vx,vy,
                                        radius*.2,radius*.3))
            pond_center=P(point.x()-vx*radius*.4*side,
                          point.y()-vy*radius*.4*side)
            add('estanque',ellipse(pond_center,radius*.56,radius*.22))
            for along in (-.42,.42):
                point_item('banco',P(point.x()+ux*radius*along-vx*radius*.48*side,
                                     point.y()+uy*radius*along-vy*radius*.48*side),2)
        elif style==30:
            play_area=ellipse(point,radius*1.36,radius*.94)
            add('nature_play',play_area)
            course_center=P(point.x()+vx*radius*.34*side,
                            point.y()+vy*radius*.34*side)
            add('rope_course',oriented_box(course_center,ux,uy,vx,vy,
                                           radius*.9,radius*.3))
            add('camino',axis.buffer(path_width/2,10),path_width,axis)
            for along,across in ((-.55,.42),(-.2,.52),(.2,.52),(.55,.42),
                                 (-.45,-.5),(.4,-.48)):
                location=P(point.x()+ux*radius*along+vx*radius*across*side,
                           point.y()+uy*radius*along+vy*radius*across*side)
                point_item('boulder',location,min(4,radius*.14))
            point_item('picnic',P(point.x()-vx*radius*.62*side,
                                  point.y()-vy*radius*.62*side),3)
        else:
            def at(x,y):
                return P(point.x()+radius*(ux*x+vx*y),point.y()+radius*(uy*x+vy*y))
            def trail(nodes,kind='camino',width=path_width):
                route=G.fromPolylineXY(nodes).smooth(3,.23)
                add(kind,route.buffer(width/2,10),width,route)

            # Keep activity zones in a usable interior while extending the main
            # circuit to follow the selected site's actual shape.
            inset=boundary.buffer(-max(path_width*.8,radius*.14),12)
            outer_routes=[]
            for polygon in parts(inset):
                loop=G.fromPolylineXY(polygon.asPolygon()[0])
                smooth=loop.smooth(2,.2)
                route=smooth if boundary.contains(smooth) else loop
                outer_routes.append(route)
                add('camino',route.buffer(path_width/2,10),path_width,route)
            walk=G.unaryUnion(outer_routes) if outer_routes else axis
            west,east=at(-.68,.04),at(.68,.02)
            junction=at(-.03,.12)
            trail([walk.nearestPoint(G.fromPointXY(west)).asPoint(),west,at(-.39,.26),
                   junction,at(.39,-.06),east,
                   walk.nearestPoint(G.fromPointXY(east)).asPoint()])
            north,south=at(.08,.70),at(.02,-.70)
            width=path_width*.66
            trail([walk.nearestPoint(G.fromPointXY(north)).asPoint(),north,at(.10,.39),
                   junction,at(-.17,-.23),south,
                   walk.nearestPoint(G.fromPointXY(south)).asPoint()],'trail',width)
            for fraction in (.12,.88):
                entry=axis.interpolate(axis.length()*fraction)
                access=walk.shortestLine(entry)
                if access.length()>path_width:
                    add('camino',access.buffer(path_width/2,8),path_width,access)

            if radius>=14:
                pond_center=at(.47,.37)
                shore=[(.14,.02),(.10,.14),(-.02,.16),(-.14,.09),(-.13,-.04),
                       (-.08,-.13),(.02,-.09),(.12,-.13),(.18,-.05)]
                edge=[P(pond_center.x()+radius*(ux*x+vx*y),
                        pond_center.y()+radius*(uy*x+vy*y)) for x,y in shore]
                add('estanque',G.fromPolygonXY([edge+[edge[0]]]).smooth(3,.22))
                court=at(.53,-.42)
                court_length=min(35,radius*.37)
                court_width=min(18,radius*.24)
                add('tennis_court',oriented_box(court,ux,uy,vx,vy,court_length,court_width))
                trail([east,at(.67,-.23),at(.53,-.42+court_width/(2*radius))],'trail',width)
                playground=at(-.50,-.32)
                add('juegos',activity_outline(playground,min(32,radius*.43),min(23,radius*.31)))
                trail([west,at(-.58,-.16),at(-.50,-.27)],'trail',width)
                add('parterre',ellipse(at(-.37,.46),radius*.23,radius*.15))

            paths_and_activities=union(rows)
            rng=random.Random(seed)  # nosec B311 - deterministic visual layout, not cryptography
            for x,y,w,h in ((-.58,.37,.49,.42),(.17,.56,.40,.48),
                            (.26,-.53,.56,.48),(-.27,-.55,.45,.50),
                            (.68,.23,.30,.48)):
                grove_center=at(x,y)
                outline=[]
                for step in range(24):
                    theta=step*math.tau/24
                    scale=rng.uniform(.78,1.20)
                    outline.append(P(grove_center.x()+radius*w*.5*math.cos(theta)*scale,
                                     grove_center.y()+radius*h*.5*math.sin(theta)*scale))
                grove=G.fromPolygonXY([outline+[outline[0]]]).smooth(2,.22).intersection(boundary)
                grove=grove.difference(paths_and_activities.buffer(path_width*.5,6))
                add('woodland',grove)
                tree_spacing=max(2.6,min(spacing*.60,5.0))
                limit=min(150,max(1,int(grove.area()/(tree_spacing*tree_spacing))))
                for index,(_,marker,_,_) in enumerate(trees(grove,tree_spacing,limit,seed+rng.randrange(10000))):
                    species='pine' if index%5==0 else 'arbol'
                    rows.append((species,marker,min(radius*.39,rng.uniform(3.9,8.5)),None))
    elif style==7:
        from .facilities import playground
        playground(boundary,point,radius,axis,path_width,add,point_item)
    elif style==8:
        road_width=road_width if road_width is not None else min(7,radius*.42)
        sidewalk_width=min(2,radius*.12)
        add('asphalt',axis.buffer(road_width/2,12),road_width,axis)
        for sign in (-1,1):
            sidewalk=axis.offsetCurve(sign*(road_width/2+sidewalk_width/2),12,G.JoinStyleRound,2)
            if not sidewalk.isEmpty():
                add('tarmac',sidewalk.buffer(sidewalk_width/2,8),sidewalk_width,sidewalk)
            if radius>road_width/2+sidewalk_width+2:
                cycle=axis.offsetCurve(sign*(road_width/2+sidewalk_width+1),12,G.JoinStyleRound,2)
                if not cycle.isEmpty():
                    add('cycle',cycle.buffer(.75,8),1.5,cycle)
        if road_width>=4 and axis.length()>8:
            distance=axis.length()*.5
            at=axis.interpolate(distance).asPoint()
            direction=axis.interpolateAngle(distance)
            dx,dy=math.cos(direction),-math.sin(direction)
            across=P(-dy,dx)
            for offset in range(-int(road_width*.36*4),int(road_width*.36*4)+1,4):
                center=P(at.x()+across.x()*offset/4,at.y()+across.y()*offset/4)
                stripe=G.fromPolylineXY([
                    P(center.x()-dx*.7,center.y()-dy*.7),
                    P(center.x()+dx*.7,center.y()+dy*.7)
                ])
                add('crosswalk',stripe.buffer(.16,4),.32,stripe)
        for distance in range(0,int(axis.length()),12):
            start=axis.interpolate(distance).asPoint()
            end=axis.interpolate(min(axis.length(),distance+4)).asPoint()
            marking=G.fromPolylineXY([start,end])
            if marking.length()>.1:
                add('lane_marking',marking.buffer(.12,4),.24,marking)
        if axis.length()>24:
            for fraction,sign in ((.22,-1),(.78,1)):
                point=axis.interpolate(axis.length()*fraction).asPoint()
                direction=axis.interpolateAngle(axis.length()*fraction)
                offset=road_width/2+sidewalk_width+1.5
                location=P(point.x()-math.sin(direction)*sign*offset,
                           point.y()-math.cos(direction)*sign*offset)
                feature=G.fromPointXY(location)
                if boundary.contains(feature):
                    rows.append(('bus_stop',feature,3,None))
    elif style==9:
        road_width=road_width if road_width is not None else min(7,max(4,radius*.14))
        if road_width>radius*.5:
            raise ValueError('The hospital access road is too wide for this site.')
        add('driveway',axis.buffer(road_width/2,12),road_width,axis)
        midpoint,ux,uy,vx,vy=axis_frame(axis,axis.length()*.5)
        heading=math.degrees(math.atan2(uy,ux))
        building_length=min(axis.length()*.38,radius*2)
        building_depth=min(22,radius*.78)
        if building_length<18 or building_depth<12:
            raise ValueError('A hospital layout needs a larger or wider selected area.')
        building=None
        building_side=0
        sides=(-1,1) if seed%2 else (1,-1)
        for scale in (1,.82,.66):
            for sign in sides:
                offset=sign*(road_width/2+3+building_depth*scale/2)
                location=P(midpoint.x()+vx*offset,midpoint.y()+vy*offset)
                candidate=building_footprint('hospital_building',location,
                                             building_length*scale,building_depth*scale,heading)
                if candidate.intersection(boundary).area()>=candidate.area()*.82:
                    building=candidate
                    building_side=sign
                    break
            if building is not None:
                break
        if building is None:
            raise ValueError('The selected area is too irregular for the hospital building. Try a wider area.')
        add('hospital_building',building)
        garden=oriented_box(
            midpoint,ux,uy,vx,vy,min(20,building_length*.3),
            min(12,building_depth*.5),
            building_side*(road_width/2+3+building_depth+7)
        )
        if garden.intersection(boundary).area()>=garden.area()*.55:
            add('medical_garden',garden)
        entry=building.centroid().asPoint()
        entry=P(entry.x()-vy*building_side*building_depth*.5,
                entry.y()-vx*building_side*building_depth*.5)
        road_edge=P(midpoint.x()+vy*building_side*road_width/2,
                    midpoint.y()+vx*building_side*road_width/2)
        access=G.fromPolylineXY([entry,road_edge])
        add('camino',access.buffer(1.8,8),3.6,access)
        if boundary.contains(G.fromPointXY(entry)):
            rows.append(('emergency_entry',G.fromPointXY(entry),2.5,None))
            sign=P(entry.x()+ux*building_length*.18,entry.y()+uy*building_length*.18)
            if boundary.contains(G.fromPointXY(sign)):
                rows.append(('wayfinding_sign',G.fromPointXY(sign),1.5,None))
        bay=oriented_box(midpoint,ux,uy,vx,vy,
                         min(12,building_length*.28),3.5,
                         building_side*(road_width/2+1.6))
        add('ambulance_bay',bay)
        dropoff=oriented_box(midpoint,ux,uy,vx,vy,
                             min(10,building_length*.25),3.2,
                             -building_side*road_width*.18)
        add('dropoff',dropoff)
        parking=None
        parking_length=min(axis.length()*.64,building_length*1.35)
        parking_depth=min(14,max(8,radius*.38))
        parking_side=-building_side
        for scale in (1,.82,.66):
            offset=parking_side*(road_width/2+2+parking_depth*scale/2)
            candidate=oriented_box(midpoint,ux,uy,vx,vy,
                                   parking_length*scale,parking_depth*scale,offset)
            if candidate.intersection(boundary).area()>=candidate.area()*.72:
                parking=candidate
                parking_length*=scale
                parking_depth*=scale
                break
        if parking is None:
            raise ValueError('The selected area is too irregular for hospital parking. Try a wider area.')
        add('parking_lot',parking)
        spaces=max(2,min(18,int(parking_length/2.8)))
        for row_index in (-1,1):
            for index in range(spaces):
                along=(index-(spaces-1)/2)*2.8
                across=row_index*min(2.7,parking_depth*.22)
                center=P(midpoint.x()+ux*along+vx*offset+vx*across,
                         midpoint.y()+uy*along+vy*offset+vy*across)
                stall=oriented_box(center,ux,uy,vx,vy,2.55,4.8)
                clipped=stall.intersection(parking)
                if clipped.area()>=stall.area()*.8:
                    add('parking_space',clipped)
        accessible=P(midpoint.x()+vx*offset-ux*parking_length*.38,
                     midpoint.y()+vy*offset-uy*parking_length*.38)
        if boundary.contains(G.fromPointXY(accessible)):
            rows.append(('accessible_parking',G.fromPointXY(accessible),2.5,None))
    elif style in (1,2,6):
        # Trace an inset walk with connecting access and a smaller activity hub.
        paths=[axis]
        if not anchors and radius>4*path_width:
            loop_area=boundary.buffer(-max(path_width*1.25,radius*.20),12)
            for inset in parts(loop_area):
                ring=G.fromPolylineXY(inset.asPolygon()[0])
                smooth=ring.smooth(2,.22)
                paths.append(smooth if boundary.contains(smooth) else ring)
        paths_geometry=G.unaryUnion(paths)
        walk=paths_geometry.buffer(path_width/2,12)
        add('camino',walk,path_width,paths_geometry)
        open_space=boundary.difference(walk.buffer(path_width*.4,8))
        spots=sorted(parts(open_space),key=lambda p:-p.area())
        if spots:
            hub,clearance=spots[0].poleOfInaccessibility(.1)
            if clearance>path_width:
                size=min(clearance*.95,12)
                surface=activity_outline if style==1 else ellipse
                add('plaza' if style!=1 else 'juegos',surface(hub.asPoint(),size*1.5,size))
                connector=paths_geometry.shortestLine(hub)
                add('camino',connector.buffer(path_width*.37,10),path_width*.74,connector)
            for patch in spots[:4]:
                center_patch,r=patch.poleOfInaccessibility(.15)
                size=min(r*.6,5)
                if size>1 and center_patch.distance(hub)>r:
                    add('parterre',ellipse(center_patch.asPoint(),size*1.8,size))
    else:
        add('camino',axis.buffer(path_width/2,12),path_width,axis)
    rows=protect_surfaces(rows)
    equip_playground(rows)
    if not rows: raise ValueError('Paths fall outside this area.')
    green=boundary.difference(union(rows))
    if green.isEmpty(): raise ValueError('Reduce the widths to leave open space.')
    add('verde',boundary)
    safe=green.buffer(-min(3,spacing*.4),6)
    if not safe.isEmpty():
        if style in (5,3):
            for sign in (-1,1):
                line=axis.offsetCurve(sign*(path_width/2+4),12,G.JoinStyleRound,2)
                for i in range(min(count//2,int(line.length()/spacing))):
                    pt=line.interpolate((i+.5)*spacing)
                    if safe.contains(pt): rows.append(('arbol',pt,5,None))
        else:
            lawn_count=count
            planted=trees(safe,spacing,lawn_count,seed,False)[:lawn_count]
            rng=random.Random(seed)  # nosec B311 - deterministic visual layout, not cryptography
            rows.extend((key,g,w*rng.uniform(.78,1.30),a) for key,g,w,a in planted)
    if style in (1,2,3,5,6,9) or 10<=style<=31:
        occupied=union([row for row in rows if row[0]!='verde'])
        for fraction in (.18,.82):
            for sign in (-1,1):
                at,ux,uy,vx,vy=axis_frame(axis,axis.length()*fraction)
                location=P(at.x()+vx*sign*(path_width/2+2.5),
                           at.y()+vy*sign*(path_width/2+2.5))
                marker=G.fromPointXY(location)
                if boundary.contains(marker) and (occupied.isEmpty() or not occupied.intersects(marker)):
                    rows.append(('banco',marker,2,None))
    return rows

def metrics(rows):
    green=[r[1] for r in rows if r[0]=='verde']
    occupied=union([r for r in rows if r[0]!='verde'])
    surface=G.unaryUnion(green) if green else G()
    if green and not occupied.isNull(): surface=surface.difference(occupied)
    return max(0,surface.area()),sum(r[0] in TREE_TYPES for r in rows)

# Photorealistic catalog artwork
MATERIALS.update({'swing': 'swing', 'slide': 'slide', 'climbing_frame': 'climbing_frame', 'seesaw': 'seesaw', 'carousel': 'carousel', 'hospital_building': 'hospital_roof', 'clinic_building': 'hospital_roof', 'school_building': 'school_roof', 'sports_hall': 'school_roof', 'residential_block': 'residential_roof', 'football_pitch': 'sports_turf', 'sports_turf': 'sports_turf', 'basketball_court': 'basketball'})
ITEMS['paper_bin']=('Litter bin','#56634f','point',1)
MATERIALS['paper_bin']='paper_bin'
ITEMS['shrub']=('Shrub','#677f3a','point',2.5)
MATERIALS['shrub']='shrub'

# Expanded Realistic artwork
ITEMS.update({'oak_autumn': ('Autumn oak', '#a88047', 'point', 7),
 'willow': ('Weeping willow', '#668854', 'point', 8),
 'olive': ('Olive tree', '#718067', 'point', 5),
 'pine': ('Stone pine', '#425d3e', 'point', 8),
 'cypress': ('Cypress', '#45654e', 'point', 2.4),
 'lavender': ('Lavender shrub', '#92729b', 'point', 1.8),
 'roses': ('Rose shrub', '#a9697d', 'point', 1.7),
 'reeds': ('Ornamental reeds', '#708659', 'point', 2.5),
 'grass_meadow': ('Wild meadow', '#809752', 'area', 0),
 'park_flowerbed': ('Wildflower bed', '#a08376', 'area', 0),
 'forest_floor': ('Leaf litter', '#82684d', 'area', 0),
 'bench_stone': ('Stone park bench', '#887b6f', 'point', 2.4),
 'bike_shelter': ('Bicycle shelter', '#838c8b', 'point', 5),
 'play_tower': ('Play tower', '#ad996e', 'point', 5),
 'picnic_shelter': ('Picnic shelter', '#9c7e59', 'point', 6),
 'path_decomposed_granite': ('Granite trail', '#c19070', 'line', 2.5),
 'path_flagstone': ('Flagstone path', '#b3ac97', 'line', 3),
 'path_cobble': ('Cobblestone path', '#a19a91', 'line', 3),
 'path_red_brick': ('Brick walkway', '#ae7961', 'line', 2.5),
 'hospital_footprint': ('Hospital roof stamp', '#a8adaf', 'point', 45),
 'clinic_footprint': ('Clinic roof stamp', '#aab4b4', 'point', 24),
 'school_footprint': ('School roof stamp', '#b8947e', 'point', 36),
 'sports_footprint': ('Sports hall roof stamp', '#9ca5a9', 'point', 35),
 'housing_footprint': ('Residential roof stamp', '#ba846e', 'point', 22)})
MATERIALS.update({'gravel_path': 'path_gravel',
 'boardwalk': 'path_boardwalk',
 'verde': 'lawn_aerial',
 'meadow': 'grass_meadow',
 'parterre': 'park_flowerbed',
 'wetland': 'wetland',
 'sandpit': 'sand_play',
 'estanque': 'water_pond',
 'rio': 'water_river',
 'canal': 'water_river',
 'hospital_building': 'roof_gravel',
 'sports_hall': 'roof_metal',
 'school_building': 'roof_metal',
 'residential_block': 'roof_terracotta',
 'edificio': 'roof_terracotta',
 'cycle': 'asphalt_cycle',
 'asphalt': 'asphalt_road',
 'basketball_court': 'sports_surface_blue',
 'gazebo': 'park_gazebo',
 'fountain': 'park_fountain',
 'bike_rack': 'bike_rack_new',
 'bike_parking': 'bike_shelter',
 'boulder': 'boulder_new',
 'bollard': 'bollard_new',
 'bus_stop': 'bus_stop_new',
 'traffic_light': 'traffic_light_new',
 'event_tent': 'event_tent_new',
 'beach_umbrella': 'beach_umbrella_new',
 'compost_bin': 'compost_bin_new',
 'dog_agility': 'dog_agility_new',
 'accessible_parking': 'accessible_parking_new',
 'wayfinding_sign': 'wayfinding_sign_new',
 'pool': 'pool_photo',
 'greenhouse': 'greenhouse_photo',
 'parking': 'parking_photo',
 'parking_lot': 'parking_photo',
 'dropoff': 'parking_photo',
 'woodland': 'woodland_photo',
 'groundcover': 'grass_meadow',
 'marsh': 'wetland',
 'reed': 'wetland',
 'field': 'bare_earth_photo',
 'dry': 'bare_earth_photo',
 'garden_plot': 'garden_photo',
 'solar': 'solar_photo',
 'orchard': 'orchard_photo',
 'crop': 'crop_photo',
 'vine': 'vine_photo',
 'garden': 'garden_photo',
 'raised_bed': 'garden_photo',
 'rail': 'rail_photo',
 'tarmac': 'concrete_photo',
 'trail': 'path_decomposed_granite',
 'median': 'grass_park',
 'roundabout': 'grass_park',
 'juegos': 'epdm',
 'nature_play': 'forest_floor',
 'community_center': 'roof_metal',
 'public_toilet': 'roof_metal',
 'university_building': 'roof_metal',
 'library_building': 'roof_gravel',
 'office_building': 'roof_gravel',
 'clinic_building': 'roof_gravel',
 'museum_building': 'roof_gravel',
 'fire_station': 'roof_metal',
 'police_station': 'roof_metal',
 'transit_station': 'roof_metal',
 'retail_building': 'roof_gravel',
 'restaurant': 'roof_terracotta',
 'cafe_building': 'roof_terracotta',
 'pavilion': 'path_boardwalk',
 'observation_deck': 'path_boardwalk',
 'deck': 'path_boardwalk',
 'puente': 'path_boardwalk',
 'beach': 'sand_play',
 'rope_course': 'forest_floor',
 'skate_bowl': 'concrete_photo',
 'skate': 'concrete_photo',
 'pump_track': 'asphalt_road',
 'helipad': 'concrete_photo',
 'ambulance_bay': 'concrete_photo',
 'oak_autumn': 'oak_autumn',
 'willow': 'willow',
 'olive': 'olive',
 'pine': 'pine',
 'cypress': 'cypress',
 'lavender': 'lavender',
 'roses': 'roses',
 'reeds': 'reeds',
 'grass_meadow': 'grass_meadow',
 'park_flowerbed': 'park_flowerbed',
 'forest_floor': 'forest_floor',
 'bench_stone': 'bench_stone',
 'bike_shelter': 'bike_shelter',
 'play_tower': 'play_tower',
 'picnic_shelter': 'picnic_shelter',
 'path_decomposed_granite': 'path_decomposed_granite',
 'path_flagstone': 'path_flagstone',
 'path_cobble': 'path_cobble',
 'path_red_brick': 'path_red_brick',
 'hospital_footprint': 'hospital_footprint',
 'clinic_footprint': 'clinic_footprint',
 'school_footprint': 'school_footprint',
 'sports_footprint': 'sports_footprint',
 'housing_footprint': 'housing_footprint'})
TREE_TYPES += ('oak_autumn', 'willow', 'olive', 'pine', 'cypress')
REALISTIC_BUILDINGS = ('hospital_footprint', 'clinic_footprint', 'school_footprint', 'sports_footprint', 'housing_footprint')
REALISTIC_NATURE = ('lavender', 'roses', 'reeds', 'grass_meadow', 'park_flowerbed', 'forest_floor')
REALISTIC_THUMBNAILS = {'hospital_building': 'hospital_footprint',
 'clinic_building': 'clinic_footprint',
 'school_building': 'school_footprint',
 'sports_hall': 'sports_footprint',
 'residential_block': 'housing_footprint'}

# Realistic expansion 0.4.4
ITEMS.update({'jacaranda': ('Jacaranda', '#8a78a9', 'point', 7),
 'magnolia': ('Magnolia', '#7b9b68', 'point', 7),
 'birch_copper': ('Copper birch', '#a67951', 'point', 6),
 'rosemary': ('Rosemary shrub', '#628068', 'point', 2),
 'agave': ('Agave', '#678d8b', 'point', 2.4),
 'succulent_bed': ('Succulent bed', '#74918a', 'point', 3),
 'wood_bench': ('Curved timber bench', '#ab7f5a', 'point', 3),
 'drinking_fountain': ('Drinking fountain', '#829592', 'point', 1),
 'play_sandpit': ('Playground sandbox', '#a98e67', 'point', 4),
 'climbing_dome': ('Climbing dome', '#9d835d', 'point', 3.5),
 'solar_shelter': ('Solar shelter', '#627783', 'point', 6),
 'tram_shelter': ('Tram shelter', '#70858b', 'point', 6),
 'school_courtyard_roof': ('School courtyard roof stamp',
                           '#bd8b69',
                           'point',
                           36),
 'library_roof': ('Library roof stamp', '#738a75', 'point', 30),
 'clinic_white_roof': ('White clinic roof stamp', '#afb8b9', 'point', 28),
 'community_hall_roof': ('Community hall roof stamp', '#9e816b', 'point', 33),
 'pine_winter': ('Scots pine', '#55734e', 'point', 7),
 'eucalyptus': ('Eucalyptus', '#79958a', 'point', 7),
 'ginkgo': ('Autumn ginkgo', '#b69a48', 'point', 6),
 'palm_fan': ('Fan palm', '#68875a', 'point', 5),
 'white_hydrangea': ('White hydrangea', '#a7aa8c', 'point', 2),
 'bougainvillea': ('Bougainvillea', '#9d6183', 'point', 2),
 'skate_ramp': ('Skate ramp', '#9d8870', 'point', 7),
 'table_tennis': ('Table tennis table', '#657c8d', 'point', 3),
 'greenhouse_stamp': ('Glass greenhouse stamp', '#8fa99e', 'point', 18),
 'fire_station_roof': ('Fire station roof stamp', '#9a8277', 'point', 27),
 'transit_roof': ('Rail station roof stamp', '#8a9297', 'point', 38),
 'cafe_terrace': ('Outdoor cafe table', '#b19c80', 'point', 3),
 'cedar': ('Atlas cedar', '#587657', 'point', 8),
 'cherry': ('Blossoming cherry', '#b49a9c', 'point', 6),
 'walnut': ('Walnut tree', '#718e54', 'point', 7),
 'poplar': ('Lombardy poplar', '#738c50', 'point', 3),
 'tree_fern': ('Tree fern', '#73915e', 'point', 4),
 'juniper': ('Juniper shrub', '#748c86', 'point', 2),
 'reed_island': ('Floating reed island', '#778d58', 'point', 3),
 'lifeguard_tower': ('Lifeguard hut', '#7392a2', 'point', 4),
 'parking_kiosk': ('Park kiosk', '#788d6b', 'point', 3),
 'shade_sail': ('Shade sail', '#c6ad85', 'point', 6),
 'park_pergola': ('Timber pergola', '#a47f58', 'point', 6),
 'outdoor_gym': ('Outdoor fitness trainer', '#758890', 'point', 3),
 'planter_round': ('Round steel planter', '#a17955', 'point', 2),
 'beach_chair': ('Beach lounger', '#7896a4', 'point', 2.2),
 'picnic_blanket': ('Picnic blanket', '#af8d83', 'point', 2),
 'ramp_boardwalk': ('Accessible ramp stamp', '#909793', 'point', 4),
 'park_information': ('Trail information kiosk', '#918472', 'point', 2.8),
 'outdoor_chess': ('Outdoor chess table', '#a29b88', 'point', 3),
 'fountain_square': ('Square reflecting fountain', '#759c9f', 'point', 5),
 'bird_bath': ('Bird bath', '#939893', 'point', 1.5),
 'tennis_net': ('Tennis net stamp', '#8d947c', 'point', 12.8),
 'goal_frame': ('Football goal stamp', '#a8aba2', 'point', 7.3),
 'swing_double': ('Garden swing bench', '#9b7c62', 'point', 3.3),
 'picnic_round': ('Round picnic table', '#a18161', 'point', 3.4),
 'splash_pad': ('Splash pad stamp', '#6a9da8', 'point', 7),
 'riverside_jetty': ('Wooden jetty stamp', '#9a8265', 'point', 8),
 'stepping_stones': ('Stepping stone crossing', '#97958b', 'point', 5),
 'terracotta_tiles': ('Aged terracotta roof', '#ae735a', 'area', 0),
 'white_limestone': ('Limestone gravel path', '#d2c8ab', 'line', 2.5),
 'permeable_paving': ('Permeable paver plaza', '#a2a094', 'area', 0),
 'rubber_play': ('Rubber play surface', '#a56962', 'area', 0),
 'drought_grass': ('Mediterranean dry meadow', '#a59a68', 'area', 0),
 'dark_pond': ('Deep green water', '#4e7168', 'area', 0),
 'wet_cobblestones': ('Wet cobblestone path', '#7f8988', 'line', 3),
 'clay_court': ('Clay court surface', '#ae6d54', 'area', 0),
 'green_roof': ('Sedum green roof', '#81906b', 'area', 0),
 'brick_red': ('Brick promenade', '#ad7c63', 'line', 3),
 'street_cobble': ('Basalt sett street', '#707271', 'line', 5),
 'granite_gray': ('Gray gravel path', '#999894', 'line', 2.5),
 'blue_pool': ('Blue pool water', '#62aeba', 'area', 0),
 'wood_chips': ('Wood-chip play surface', '#b79970', 'area', 0),
 'mown_lawn': ('Mown sports lawn', '#779455', 'area', 0),
 'lavender_meadow': ('Lavender flowerbed', '#8d8193', 'area', 0),
 'white_sand': ('Ivory sand', '#d7c7a6', 'area', 0),
 'stone_steps': ('Limestone steps', '#aaa18b', 'line', 3),
 'dark_gravel': ('Basalt gravel path', '#797a72', 'line', 2.5),
 'oak_deck': ('Oak boardwalk', '#ae8a66', 'line', 2.5),
 'water_lilies': ('Lily pond surface', '#5b7955', 'area', 0),
 'street_concrete': ('Concrete walkway', '#b3ac9d', 'line', 3)})
MATERIALS.update({'estanque': 'dark_pond',
 'pool': 'blue_pool',
 'sandpit': 'white_sand',
 'boardwalk': 'oak_deck',
 'jacaranda': 'jacaranda',
 'magnolia': 'magnolia',
 'birch_copper': 'birch_copper',
 'rosemary': 'rosemary',
 'agave': 'agave',
 'succulent_bed': 'succulent_bed',
 'wood_bench': 'wood_bench',
 'drinking_fountain': 'drinking_fountain',
 'play_sandpit': 'play_sandpit',
 'climbing_dome': 'climbing_dome',
 'solar_shelter': 'solar_shelter',
 'tram_shelter': 'tram_shelter',
 'school_courtyard_roof': 'school_courtyard_roof',
 'library_roof': 'library_roof',
 'clinic_white_roof': 'clinic_white_roof',
 'community_hall_roof': 'community_hall_roof',
 'pine_winter': 'pine_winter',
 'eucalyptus': 'eucalyptus',
 'ginkgo': 'ginkgo',
 'palm_fan': 'palm_fan',
 'white_hydrangea': 'white_hydrangea',
 'bougainvillea': 'bougainvillea',
 'skate_ramp': 'skate_ramp',
 'table_tennis': 'table_tennis',
 'greenhouse_stamp': 'greenhouse_stamp',
 'fire_station_roof': 'fire_station_roof',
 'transit_roof': 'transit_roof',
 'cafe_terrace': 'cafe_terrace',
 'cedar': 'cedar',
 'cherry': 'cherry',
 'walnut': 'walnut',
 'poplar': 'poplar',
 'tree_fern': 'tree_fern',
 'juniper': 'juniper',
 'reed_island': 'reed_island',
 'lifeguard_tower': 'lifeguard_tower',
 'parking_kiosk': 'parking_kiosk',
 'shade_sail': 'shade_sail',
 'park_pergola': 'park_pergola',
 'outdoor_gym': 'outdoor_gym',
 'planter_round': 'planter_round',
 'beach_chair': 'beach_chair',
 'picnic_blanket': 'picnic_blanket',
 'ramp_boardwalk': 'ramp_boardwalk',
 'park_information': 'park_information',
 'outdoor_chess': 'outdoor_chess',
 'fountain_square': 'fountain_square',
 'bird_bath': 'bird_bath',
 'tennis_net': 'tennis_net',
 'goal_frame': 'goal_frame',
 'swing_double': 'swing_double',
 'picnic_round': 'picnic_round',
 'splash_pad': 'splash_pad',
 'riverside_jetty': 'riverside_jetty',
 'stepping_stones': 'stepping_stones',
 'terracotta_tiles': 'terracotta_tiles',
 'white_limestone': 'white_limestone',
 'permeable_paving': 'permeable_paving',
 'rubber_play': 'rubber_play',
 'drought_grass': 'drought_grass',
 'dark_pond': 'dark_pond',
 'wet_cobblestones': 'wet_cobblestones',
 'clay_court': 'clay_court',
 'green_roof': 'green_roof',
 'brick_red': 'brick_red',
 'street_cobble': 'street_cobble',
 'granite_gray': 'granite_gray',
 'blue_pool': 'blue_pool',
 'wood_chips': 'wood_chips',
 'mown_lawn': 'mown_lawn',
 'lavender_meadow': 'lavender_meadow',
 'white_sand': 'white_sand',
 'stone_steps': 'stone_steps',
 'dark_gravel': 'dark_gravel',
 'oak_deck': 'oak_deck',
 'water_lilies': 'water_lilies',
 'street_concrete': 'street_concrete'})
ITEM_ALIASES.update({'jacaranda': 'jacaranda',
 'magnolio': 'magnolia',
 'abedul otoñal': 'birch_copper',
 'romero': 'rosemary',
 'agave': 'agave',
 'jardín de suculentas': 'succulent_bed',
 'banco curvo': 'wood_bench',
 'fuente de beber': 'drinking_fountain',
 'arenero infantil': 'play_sandpit',
 'cúpula de escalada': 'climbing_dome',
 'marquesina solar': 'solar_shelter',
 'parada de tranvía': 'tram_shelter',
 'cubierta de escuela con patio': 'school_courtyard_roof',
 'cubierta de biblioteca': 'library_roof',
 'cubierta blanca de clínica': 'clinic_white_roof',
 'cubierta de centro comunitario': 'community_hall_roof',
 'pino silvestre': 'pine_winter',
 'eucalipto': 'eucalyptus',
 'ginkgo otoñal': 'ginkgo',
 'palmito': 'palm_fan',
 'hortensia blanca': 'white_hydrangea',
 'buganvilla': 'bougainvillea',
 'rampa de skate': 'skate_ramp',
 'mesa de ping pong': 'table_tennis',
 'invernadero cenital': 'greenhouse_stamp',
 'cubierta de parque de bomberos': 'fire_station_roof',
 'cubierta de estación de tren': 'transit_roof',
 'mesa de terraza': 'cafe_terrace',
 'cedro del atlas': 'cedar',
 'cerezo en flor': 'cherry',
 'nogal': 'walnut',
 'álamo lombardo': 'poplar',
 'helecho arborescente': 'tree_fern',
 'enebro': 'juniper',
 'isla flotante de juncos': 'reed_island',
 'caseta de socorrista': 'lifeguard_tower',
 'quiosco de parque': 'parking_kiosk',
 'vela de sombra': 'shade_sail',
 'pérgola de madera': 'park_pergola',
 'máquina de gimnasia exterior': 'outdoor_gym',
 'jardinera redonda': 'planter_round',
 'tumbona de playa': 'beach_chair',
 'manta de picnic': 'picnic_blanket',
 'rampa accesible cenital': 'ramp_boardwalk',
 'panel de información de sendero': 'park_information',
 'mesa exterior de ajedrez': 'outdoor_chess',
 'fuente cuadrada': 'fountain_square',
 'bañera para aves': 'bird_bath',
 'red de tenis cenital': 'tennis_net',
 'portería de fútbol cenital': 'goal_frame',
 'banco columpio de jardín': 'swing_double',
 'mesa redonda de picnic': 'picnic_round',
 'zona de chorros cenital': 'splash_pad',
 'embarcadero de madera cenital': 'riverside_jetty',
 'paso de piedras': 'stepping_stones',
 'tejas envejecidas': 'terracotta_tiles',
 'sendero de grava caliza': 'white_limestone',
 'pavimento permeable': 'permeable_paving',
 'pavimento de caucho': 'rubber_play',
 'pradera mediterránea seca': 'drought_grass',
 'agua verde profunda': 'dark_pond',
 'sendero de adoquines húmedos': 'wet_cobblestones',
 'superficie de tierra batida': 'clay_court',
 'cubierta vegetal de sedum': 'green_roof',
 'paseo de ladrillo': 'brick_red',
 'calle de basalto': 'street_cobble',
 'sendero de gravilla gris': 'granite_gray',
 'agua azul de piscina': 'blue_pool',
 'astillas de madera': 'wood_chips',
 'césped deportivo cortado': 'mown_lawn',
 'parterre de lavanda': 'lavender_meadow',
 'arena marfil': 'white_sand',
 'escalones de caliza': 'stone_steps',
 'sendero de grava basáltica': 'dark_gravel',
 'pasarela de roble': 'oak_deck',
 'estanque de nenúfares': 'water_lilies',
 'paseo de hormigón': 'street_concrete'})
TREE_TYPES += ('jacaranda', 'magnolia', 'birch_copper', 'pine_winter', 'eucalyptus', 'ginkgo', 'palm_fan', 'cedar', 'cherry', 'walnut', 'poplar', 'tree_fern')
REALISTIC_NATURE += ('rosemary', 'agave', 'succulent_bed', 'white_hydrangea', 'bougainvillea', 'juniper', 'reed_island', 'drought_grass', 'lavender_meadow')
REALISTIC_BUILDINGS += ('school_courtyard_roof', 'library_roof', 'clinic_white_roof', 'community_hall_roof', 'greenhouse_stamp', 'fire_station_roof', 'transit_roof')
REALISTIC_THUMBNAILS.update({'clinic_building': 'clinic_white_roof',
 'school_building': 'school_courtyard_roof',
 'library_building': 'library_roof',
 'community_center': 'community_hall_roof',
 'fire_station': 'fire_station_roof',
 'transit_station': 'transit_roof',
 'greenhouse': 'greenhouse_stamp'})

ITEMS['play_castle']=('Adventure tower complex','#d89148','point',13)
MATERIALS['play_castle']='play_castle'
ITEM_ALIASES['castillo infantil']='play_castle'
MATERIALS.update({'sports_track':'rubber_play','tennis_court':'tennis','pool':'blue_pool',
                  'camino':'path_decomposed_granite','juegos':'epdm'})

from .finishes import PALETTES, FAMILY, ROOFS, STRIPS
for family,options in PALETTES.items():
    for key,label,swatch,_ in options:
        ITEMS[key]=(label,swatch,'area' if family=='roof' else 'line',{'roof':0,'path':3,'road':7}[family])
        MATERIALS[key]={'roof':'roof_terracotta','road':'asphalt_road','path':'path_decomposed_granite'}[family]
ITEM_ALIASES.update({'una casa':'single_building','tejado unico':'single_building','edificio unico':'single_building',
                     'single house':'single_building','carretera de layout':'layout_road','camino de layout':'layout_path'})

# Surfaces have stable item names so a QGIS project can reopen a chosen colour.
GROUND_COLORS={
 'sand':('#dfbf91','arena|beige'), 'ivory':('#efebd8','marfil|white|blanco|blanca'),
 'silver':('#b7bab8','plata|gris claro|light grey'), 'slate':('#697079','pizarra|gris|gray|grey'),
 'charcoal':('#383d42','negro|negra|black|carbon'), 'brown':('#8d6249','marron|chocolate'),
 'terracotta':('#bd704a','terracota|teja'), 'red':('#b14842','rojo|roja|vermell'),
 'orange':('#e28943','naranja'), 'yellow':('#e5c355','amarillo|amarilla'),
 'olive':('#909755','oliva'), 'green':('#589762','verde|verd'),
 'mint':('#91c7a6','menta'), 'teal':('#308b8b','turquesa|turquoise'),
 'sky':('#87bddd','celeste|azul claro'), 'blue':('#416fba','azul|blau'),
 'navy':('#34456b','azul marino|azul oscuro'), 'violet':('#916dab','violeta|purple|morado'),
 'pink':('#d788a0','rosa'), 'ochre':('#bf934c','ocre')}
for hue,(color,aliases) in GROUND_COLORS.items():
    key='ground_'+hue
    ITEMS[key]=('Ground · '+hue.title(),color,'area',0)
    ITEM_ALIASES['suelo '+aliases.split('|')[0]]=key
EXTRA_ROUTES={
 'limestone_walk':('Limestone path','#ddd5c4',2.4,'white_limestone','camino de caliza'),
 'mulch_walk':('Bark path','#815842',1.8,'wood_chips','camino de corteza'),
 'sand_walk':('Sand path','#d9c6a3',2,'sand','camino de arena'),
 'slate_walk':('Dark gravel path','#73706e',2.5,'dark_gravel','camino de grava oscura'),
 'permeable_road':('Permeable road','#afa9a2',6,'permeable_paving','carretera permeable'),
 'cobble_road':('Cobbled street','#888889',5,'wet_cobblestones','calle adoquinada'),
 'concrete_road':('Concrete road','#b4b1ac',7,'street_concrete','carretera de hormigon'),
 'rural_road':('Rural road','#b79a72',4,'path_decomposed_granite','camino rural')}
for key,(label,color,width,mat,alias) in EXTRA_ROUTES.items():
    ITEMS[key]=(label,color,'line',width)
    MATERIALS[key]=mat
    ITEM_ALIASES[alias]=key
ITEMS['hospitals']=('Hospitals','#b9bec5','area',0)
ITEMS['hospital_footprint']=('Single Hospital','#a8adaf','point',45)
ITEM_ALIASES.update({'hospital roof stamp':'hospital_footprint','hospital individual':'hospital_footprint',
 'hospitales':'hospitals','river':'rio','rio':'rio','rivers':'rio','columpios':'swing','swings':'swing'})

ITEMS['ground_rubber_blue']=('Blue rubber flooring','#416fba','area',0)

# High-resolution authenticated grass surfaces; catalog thumbnails are local.
GRASS_FILES = {'verde': 'park_grass_natural.png', 'ground_grass_natural': 'park_grass_natural.png', 'ground_grass_meadow': 'park_grass_meadow.png', 'ground_grass_mown': 'park_grass_mown.png'}
ITEMS.update({
    'ground_grass_natural':('Natural park grass','#78834c','area',0),
    'ground_grass_meadow':('Mediterranean meadow grass','#92915a','area',0),
    'ground_grass_mown':('Maintained lawn','#658144','area',0),
})
ITEM_ALIASES.update({
    'cesped natural':'ground_grass_natural','natural grass':'ground_grass_natural',
    'pradera mediterranea':'ground_grass_meadow','mediterranean meadow':'ground_grass_meadow',
    'cesped cuidado':'ground_grass_mown','mown grass':'ground_grass_mown','mown lawn':'ground_grass_mown',
})

from .urban import URBAN
for _k,_u in URBAN.items():
    ITEMS[_k]=(_u['label'],'#91a7a5','line' if _u['group']=='Urban roads' else 'area',_u['width'])
    for _alias in _u['aliases']:ITEM_ALIASES.setdefault(_alias,_k)
