const labels = [
    [40.797, -73.967, "Manhattan"], [40.646, -73.964, "Brooklyn"], [40.735, -73.841, "Queens"],
    [40.851, -73.859, "The Bronx"], [40.579, -74.145, "Staten Island"],
    [40.749, -74.064, "New Jersey", "district"], [40.78, -74.00, "Hudson River", "water"],
    [40.771, -73.941, "East River", "water"], [40.675, -74.046, "Upper Bay", "water"],
    [40.746, -73.998, "Chelsea", "district"], [40.715, -74.006, "Tribeca", "district"],
    [40.719, -73.956, "Williamsburg", "district"], [40.697, -73.916, "Bushwick", "district"],
    [40.761, -73.92, "Astoria", "district"], [40.755, -73.885, "Jackson Heights", "district"],
    [40.787, -73.95, "East Harlem", "district"], [40.675, -73.948, "Crown Heights", "district"],
];

function element(tag, content, cls) {
    const node = document.createElement(tag);
    if (content) node.textContent = content;
    if (cls) node.className = cls;
    return node;
}

function popup(record) {
    const body = element("div");
    body.append(element("strong", record.title), element("small", record.detail));
    if (record.source !== "Foursquare" && record.url && /^https?:\/\//i.test(record.url)) {
        const link = element("a", record.source || "Venue details");
        link.href = record.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        if (record.source === "Yelp") {
            const logo = element("img");
            logo.src = new URL("app/static/yelp/logo.png", document.baseURI).href;
            logo.alt = "View on Yelp";
            link.replaceChildren(logo, document.createTextNode(" Read reviews"));
        }
        body.append(link);
    }
    if (record.foursquare && /^https:\/\//i.test(record.foursquare)) {
        const link = element("a","Powered by Foursquare");
        link.href = record.foursquare;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        body.append(link);
    }
    return body;
}

function paintAtlas(map) {
    const base = L.canvas({pane:"atlasBase", padding:.3});
    const background = {renderer:base, interactive:false, stroke:false, fillOpacity:1};
    L.polygon(atlas.land.map(ring => [ring]), {...background, fillColor:"#ecebe1"}).addTo(map);
    L.polygon(atlas.boroughs, {...background, fillColor:"#fbf8ed", stroke:true, color:"#d1cfc3", weight:.7}).addTo(map);
    L.polygon(atlas.parks, {...background, fillColor:"#ccdebf"}).addTo(map);
    L.polygon(atlas.water, {...background, fillColor:"#c5e0e3"}).addTo(map);
    L.polyline(atlas.roads, {renderer:base, interactive:false, color:"#d6cfc0", weight:1, opacity:.77}).addTo(map);

    const transit = L.layerGroup();
    const tracks = L.canvas({pane:"atlasTracks", padding:.3}).addTo(map);
    for (const [route, color, points] of atlas.lines) {
        L.polyline(points, {renderer:tracks, color, weight:2.7, opacity:.83})
            .bindPopup(() => popup({title:route + " train", detail:"Subway network overview"})).addTo(transit);
    }
    const stations = L.layerGroup();
    for (const [lat,lon,title] of atlas.stops) {
        L.circleMarker([lat,lon], {renderer:tracks, radius:2.3, color:"#4c575b", weight:1, fillOpacity:1, fillColor:"#fff"})
            .bindPopup(() => popup({title, detail:"Subway station"})).addTo(stations);
    }
    const names = L.layerGroup();
    for (const [lat,lon,name,cls] of labels) {
        L.marker([lat,lon], {interactive:false, keyboard:false, pane:"atlasNames",
            icon:L.divIcon({className:"map-label " + (cls || ""), html:element("span",name),
                            iconSize:[1,1], iconAnchor:[0,0]})}).addTo(names);
    }
    return {transit, stations, names};
}

const kinds = {
    train: {label:"Train", color:"#51498e", weight:4},
    walk: {label:"Walk", color:"#008270", weight:4, dashArray:"6 5"},
    ferry: {label:"Ferry", color:"#04749e", weight:4, dashArray:"12 3 2 3"},
    link: {label:"Schematic", color:"#576c76", weight:3, dashArray:"1 6"},
};
const icons = {
    meeting:[34,"★",5], alternative:[23,"◇",4], nearby:[17,"•",3],
    origin:[23,"●",4], boarding:[22,"",4], station:[10,"",2], door:[8,"",1],
};

function drawResults(map, data) {
    const colors = ["#5345a0","#b84327","#007568"];
    const riders = new Map();
    for (const path of data.paths) {
        if (riders.has(path.rider)) continue;
        const number = Number(path.rider.match(/\d+$/)?.[0]) || riders.size+1;
        riders.set(path.rider, {number, color:colors[(number-1) % colors.length]});
    }
    for (const path of data.paths) {
        const style = kinds[path.kind];
        L.polyline(path.points, {color:"#fff", weight:style.weight+2.5, opacity:.85, interactive:false}).addTo(map);
    }
    for (const path of data.paths) {
        const style = kinds[path.kind];
        L.polyline(path.points, {...style, color:riders.get(path.rider).color, lineCap:"round"})
            .bindPopup(() => popup({title:path.title})).addTo(map);
    }
    // One popup can list several businesses at an address, including a public meeting point.
    const at = new Map();
    for (const pin of data.markers) {
        const key = pin.point.join(",") + (["meeting","alternative","nearby"].includes(pin.kind) ? "place" : pin.kind);
        const pins = at.get(key) || [];
        pins.push(pin);
        at.set(key,pins);
    }
    for (const pins of at.values()) {
        const pin = pins.find(p => p.kind === "meeting") || pins[0];
        const [size, symbol, order] = icons[pin.kind];
        const dot = element("span",symbol,"marker-dot " + pin.kind);
        let width = size;
        let title = pin.title;
        if (pin.kind === "boarding") {
            for (const p of pins) {
                const rider = riders.get(p.rider);
                const badge = element("b",String(rider?.number || p.rider));
                badge.style.background = rider?.color || colors[0];
                dot.append(badge);
            }
            width *= pins.length;
            title = pins.map(p => p.rider).join(" and ") + " board at " + pin.title;
        }
        dot.setAttribute("aria-hidden","true");
        const marker = L.marker(pin.point, {title, alt:title, riseOnHover:true, zIndexOffset:order*1000,
            icon:L.divIcon({className:"marker-wrap", html:dot, iconSize:[width,size], iconAnchor:[width/2,size/2]})});
        marker.addTo(map).bindPopup(() => {
            const body = element("div");
            for (const p of pins) body.append(popup(p));
            return body;
        }, {maxHeight:200});
        if (pin.kind === "meeting") marker.bindTooltip(element("strong",pin.title), {direction:"top", offset:[0,-16]});
    }
    if (data.markers.length) {
        const key = L.control({position:"bottomleft"});
        key.onAdd = () => {
            const box = element("div",null,"map-key");
            const places = element("div",null,"places");
            places.append(element("span","Meeting point","meeting"));
            if (data.markers.some(p => p.kind === "nearby")) places.append(element("span","Nearby place","nearby"));
            box.append(places);
            const roster = element("div",null,"riders");
            for (const [name,rider] of riders) {
                const friend = element("span",name);
                friend.style.setProperty("--rider",rider.color);
                roster.append(friend);
            }
            if (riders.size) box.append(roster);
            for (const kind of Object.keys(kinds)) {
                if (data.paths.some(p => p.kind === kind)) box.append(element("span",kinds[kind].label,kind));
            }
            return box;
        };
        key.addTo(map);
    }
}

export default function routeMap({parentElement, data}) {
    const canvas = parentElement.querySelector(".map");
    // Streamlit can update data on an existing component before it calls unmount cleanup.
    canvas.disposeMap?.();
    canvas.dataset.overview = Boolean(data.overview);
    canvas.setAttribute("aria-label",data.overview ? "Interactive NYC subway map" : "Interactive meetup and route map");
    const view = JSON.stringify([data.area, data.private]);
    // Browsing the next page of places keeps the map on the neighborhood.
    let inNeighborhood = !data.overview && canvas.dataset.view === view && canvas.dataset.nearby === "true";
    canvas.dataset.view = view;
    canvas.dataset.nearby = String(inNeighborhood);
    const map = L.map(canvas, {zoomControl:false, scrollWheelZoom:false, zoomAnimation:false, minZoom:9, maxZoom:19, zoomSnap:.25,
                              maxBounds:[[40.36,-74.5],[41.04,-73.48]], maxBoundsViscosity:.8});
    for (const [name,level] of [["atlasBase",210],["atlasTiles",240],["atlasTracks",300],["atlasNames",310]]) {
        map.createPane(name).style.zIndex = level;
    }
    map.attributionControl.setPrefix(false);
    map.attributionControl.addAttribution('<a href="https://www.mta.info/developers" target="_blank" rel="noopener">MTA</a> · <a href="https://opendata.cityofnewyork.us/" target="_blank" rel="noopener">NYC</a> · <a href="https://www.census.gov/geographies/mapping-files.html" target="_blank" rel="noopener">US Census</a>');
    const {transit, stations, names} = paintAtlas(map);
    const streets = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        pane:"atlasTiles", maxZoom:19, referrerPolicy:"strict-origin-when-cross-origin",
        attribution:'© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>',
    });
    // The local geographic layers remain underneath the tiles during a network outage.
    const toggle = (layer,on) => on ? layer.addTo(map) : layer.remove();
    let streetView = !data.overview;
    const serviceLayer = () => {
        toggle(streets,streetView);
        toggle(transit,!streetView);
        toggle(names,!streetView);
        toggle(stations,!streetView && map.getZoom()>=11.5);
    };
    if (data.overview) {
        map.setView([40.733,-73.965],canvas.clientWidth<480?11.25:11.5);
    } else {
        drawResults(map,data);
    }
    function frame(nearby) {
        if (data.overview) return map.setView([40.733,-73.965],canvas.clientWidth<480?11.25:11.5);
        const pts = [data.center];
        if (!nearby) data.paths.forEach(p => pts.push(...p.points));
        for (const marker of data.markers) {
            if (marker.kind === "nearby" || marker.kind === "meeting") pts.push(marker.point);
        }
        map.fitBounds(L.latLngBounds(pts), {paddingTopLeft:[33,49],paddingBottomRight:[33,42],maxZoom:16});
    }
    if (!data.overview) frame(inNeighborhood);
    map.on("zoomend",serviceLayer);
    serviceLayer();
    const views = L.control({position:"topleft"});
    views.onAdd = () => {
        const box = element("div",null,"map-tools");
        L.DomEvent.disableClickPropagation(box);
        const labels = data.overview ? ["Subway","Streets"] : ["Routes","Nearby"];
        const buttons = labels.map((label,index) => {
            const btn = element("button",label);
            btn.type = "button";
            btn.setAttribute("aria-pressed",String(index===Number(inNeighborhood)));
            btn.onclick = () => {
                if (data.overview) {
                    streetView = Boolean(index);
                    serviceLayer();
                } else {
                    inNeighborhood = Boolean(index);
                    canvas.dataset.nearby = String(inNeighborhood);
                    frame(inNeighborhood);
                }
                buttons.forEach((b,i) => b.setAttribute("aria-pressed",String(i===index)));
            };
            box.append(btn);
            return btn;
        });
        return box;
    };
    views.addTo(map);
    L.control.zoom({position:"topright"}).addTo(map);
    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(canvas);
    const dispose = () => {
        if (canvas.disposeMap !== dispose) return;
        observer.disconnect();
        map.remove();
        delete canvas.disposeMap;
    };
    canvas.disposeMap = dispose;
    return dispose;
}
