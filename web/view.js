const $ = (s) => document.querySelector(s),
  canvas = $("canvas"),
  c = canvas.getContext("2d");
let tiles,
  images,
  data,
  rank = 0,
  busy = false;
async function get(path) {
  let r = await fetch(path);
  if (!r.ok) throw Error();
  return r.json();
}
function draw() {
  const row = data.top[rank],
    seen = new Set(),
    size = 96,
    w = size / Math.SQRT2;
  $("#csv").href = "/records/" + row.id + ".csv";
  row.board.forEach((v, i) => {
    const p = v >> 2;
    c.save();
    c.translate((i % 16) * size + 48, Math.floor(i / 16) * size + 48);
    c.fillStyle = "#355764";
    c.fillRect(-48, -48, 96, 96);
    for (let d = 0; d < 4; d++) {
      let id = tiles[p][(v + d) % 4];
      c.save();
      c.beginPath();
      c.moveTo(0, 0);
      c.lineTo(-48, -48);
      c.lineTo(48, -48);
      c.closePath();
      c.clip();
      if (id > 0) {
        c.translate(0, -48);
        c.rotate(Math.PI / 4);
        c.drawImage(images[id - 1], -w / 2, -w / 2, w, w);
      }
      c.restore();
      c.strokeStyle = "#323232";
      c.lineWidth = 1.6;
      c.stroke();
      c.rotate(Math.PI / 2);
    }
    if (seen.has(p) && $("#marks").checked) {
      c.fillStyle = "#100d18";
      c.beginPath();
      c.arc(0, 0, 24, 0, 7);
      c.fill();
      c.fillStyle = "white";
      c.font = "bold 30px monospace";
      c.fillText("B", -9, 10);
    }
    seen.add(p);
    c.restore();
  });
  $("#podium").replaceChildren(
    ...data.top.map(({ B }, i) => {
      let b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-pressed", i === rank);
      b.innerHTML =
        "<span>0" +
        (i + 1) +
        "</span><span>" +
        (256 - B) +
        " A</span><strong>" +
        B +
        " B</strong>";
      b.onclick = () => {
        rank = i;
        draw();
      };
      return b;
    }),
  );
}
canvas.onpointermove = (e) => {
  if (!data) return;
  let i =
    Math.floor((e.offsetY * 16) / canvas.clientHeight) * 16 +
    Math.floor((e.offsetX * 16) / canvas.clientWidth);
  $("#coords").textContent = "Pièce " + ((data.top[rank].board[i] >> 2) + 1);
};
canvas.onpointerleave = () => ($("#coords").textContent = "480 / 480");
$("#marks").onchange = draw;
function show(d) {
  const changed =
    data?.top.map((t) => t.id).join() != d.top.map((t) => t.id).join();
  data = d;
  $("#status").textContent = d.enabled
    ? "Calcul actif"
    : d.error
      ? "Erreur de calcul"
      : "Calcul arrêté";
  $("#status").classList.toggle("on", d.enabled);
  $("#heading").textContent = d.enabled
    ? "Recherche en cours"
    : "Calcul en pause";
  $("#switch").disabled = false;
  $("#switch").textContent = d.enabled ? "Désactiver" : "Activer";
  if (changed) draw();
}
async function refresh() {
  if (busy || document.hidden) return;
  busy = true;
  try {
    show(await get("/api/status"));
  } catch {
    $("#status").classList.remove("on");
    $("#status").textContent = "Hors connexion";
  } finally {
    busy = false;
  }
}
$("form").onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  busy = true;
  try {
    const r = await fetch("/api/compute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: !data.enabled, code: $("#code").value }),
    });
    if (!r.ok) throw Error();
    show(await r.json());
    $("output").textContent = "Commande confirmée";
  } catch {
    $("output").textContent = "Commande refusée. Utilisez un nouveau code.";
  } finally {
    $("#code").value = "";
    busy = false;
  }
};
async function init() {
  tiles = await get("/api/tiles");
  images = await Promise.all(
    tiles[0] &&
      Array.from({ length: 22 }, async (_, i) => {
        let img = new Image();
        img.src = "/web/pattern" + (i + 1) + ".png";
        await img.decode();
        return img;
      }),
  );
  await refresh();
  setInterval(refresh, 15000);
  document.addEventListener("visibilitychange", refresh);
}
init().catch(() => ($("#status").textContent = "Chargement impossible"));
