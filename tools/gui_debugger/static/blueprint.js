const $ = id => document.getElementById(id);
const qs = (selector, root = document) => root.querySelector(selector);
const qsa = (selector, root = document) => [...root.querySelectorAll(selector)];
const clone = value => JSON.parse(JSON.stringify(value));
const esc = value => String(value ?? "").replace(/[&<>'"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[ch]));

const state = {
  games: [],
  package: null,
  graph: null,
  nodeTypes: new Map(),
  selected: null,
  selectedNodes: new Set(),
  pendingPin: null,
  drag: null,
  selectionDrag: null,
  trace: new Set(),
  nestedTrace: new Map(),
  problems: [],
  history: [],
  future: [],
  clipboard: null,
  navigation: [],
  mode: "design",
  zoom: 1,
  contextPosition: {x: 140, y: 140},
  contextCompatiblePin: null,
  recentNodes: JSON.parse(localStorage.getItem("bp-recent-nodes") || "[]"),
  favorites: JSON.parse(localStorage.getItem("bp-favorite-nodes") || "[]"),
  components: {version:"1.0", components:[]},
  selectedComponentId: null,
  componentFilter: "all",
  assets: [],
  templates: [],
  debugPause: null,
  debugEnabled: false,
  bottomTab: "problems",
  draftDirty: false,
  draftTimer: null,
};

function toast(message, ok = true) {
  const el = $("bpToast");
  el.textContent = message;
  el.className = `toast show ${ok ? "" : "error"}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 2800);
}
function log(message, data = null) {
  const now = new Date().toLocaleTimeString("fa-IR");
  const line = `[${now}] ${message}${data == null ? "" : `\n${JSON.stringify(data, null, 2)}`}`;
  $("bpConsole").textContent = `${line}\n${$("bpConsole").textContent}`.slice(0, 30000);
}
async function api(url, options = {}) {
  const init = {...options};
  if (!(init.body instanceof FormData)) init.headers = {"Content-Type":"application/json", ...(init.headers || {})};
  const response = await fetch(url, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.ok === false) throw new Error(data.message || `HTTP ${response.status}`);
  return data;
}

function currentGameId(){ return $("bpGame").value; }
function currentGraphId(){ return state.graph?.graph_id || $("bpGraph").value; }
function graphSnapshot(){
  if (!state.graph) return null;
  return clone({
    title: state.graph.title, kind: state.graph.kind, notes: state.graph.notes || "",
    input_types: state.graph.input_types || {}, output_types: state.graph.output_types || {},
    nodes: state.graph.nodes || [], connections: state.graph.connections || []
  });
}
function recordHistory(){
  const snapshot = graphSnapshot();
  if (!snapshot) return;
  state.history.push(snapshot);
  if (state.history.length > 100) state.history.shift();
  state.future = [];
  updateUndoButtons();
  markDirty();
}
function restoreSnapshot(snapshot){
  if (!state.graph || !snapshot) return;
  Object.assign(state.graph, clone(snapshot));
  state.selected = null;
  state.selectedNodes.clear();
  state.pendingPin = null;
  renderGraph();
  markDirty();
}
function undo(){ if (!state.history.length) return; state.future.push(graphSnapshot()); restoreSnapshot(state.history.pop()); }
function redo(){ if (!state.future.length) return; state.history.push(graphSnapshot()); restoreSnapshot(state.future.pop()); }
function updateUndoButtons(){ $("bpUndo").disabled = !state.history.length; $("bpRedo").disabled = !state.future.length; }
function markDirty(){
  state.draftDirty = true;
  $("bpStatus").textContent = "تغییرات ذخیره‌نشده";
  clearTimeout(state.draftTimer);
  state.draftTimer = setTimeout(saveLocalDraft, 700);
  refreshClientProblems();
}
function draftKey(){ return state.graph ? `bp-draft:${currentGameId()}:${state.graph.graph_id}` : ""; }
function saveLocalDraft(){
  if (!state.graph || !state.draftDirty) return;
  localStorage.setItem(draftKey(), JSON.stringify({saved_at:Date.now(), graph:graphSnapshot()}));
}
function clearLocalDraft(){ if (draftKey()) localStorage.removeItem(draftKey()); state.draftDirty = false; }
function maybeRestoreDraft(){
  const raw = localStorage.getItem(draftKey());
  if (!raw) return;
  try {
    const draft = JSON.parse(raw);
    if (draft?.graph && confirm("یک Draft ذخیره‌نشده برای این Graph پیدا شد. بازیابی شود؟")) restoreSnapshot(draft.graph);
  } catch (_) {}
}

function definition(nodeOrType){
  const typeId = typeof nodeOrType === "string" ? nodeOrType : nodeOrType?.type_id;
  return state.nodeTypes.get(typeId) || {type_id:typeId,label:typeId,category:"Unknown",input_pins:[],output_pins:[],config_schema:{},description:""};
}
function variableSpec(node){ return (state.package?.variables || []).find(item => item.id === node.config?.variable_id); }
function componentSpec(componentId){ return (state.components.components || []).find(item => item.component_id === componentId); }
function typeColor(type){
  if (type === "bool") return "#ef6f7c";
  if (["int","float"].includes(type)) return "#52d6b0";
  if (type === "string") return "#ff7eb6";
  if (type === "player_id") return "#6f96ff";
  if (String(type).startsWith("list")) return "#f4c861";
  if (["entity","card","piece","deck","dice"].includes(type)) return "#c085ff";
  return "#4cbcff";
}
function unwrapOptional(type){ return String(type || "any").replace(/^optional\[(.*)\]$/, "$1"); }
function compatible(source, target){
  source = unwrapOptional(source); target = unwrapOptional(target);
  if ([source,target].includes("any") || source === target) return true;
  if (source === "int" && target === "float") return true;
  if (["card","piece","deck","dice","token","board","zone","counter"].includes(source) && target === "entity") return true;
  const listA = source.match(/^list\[(.+)]$/), listB = target.match(/^list\[(.+)]$/);
  if (listA && listB) return compatible(listA[1], listB[1]);
  return false;
}
function dynamicPins(node, direction){
  if (node.type_id === "flow.sequence") {
    if (direction === "input") return [{id:"exec",label:"Exec",kind:"exec",data_type:"exec",direction:"input"}];
    const outputs = node.config?.outputs || Array.from({length:Number(node.config?.count || 2)}, (_, index) => `then_${index+1}`);
    return outputs.map(id => ({id:String(id),label:String(id),kind:"exec",data_type:"exec",direction:"output"}));
  }
  if (node.type_id === "flow.switch") {
    if (direction === "input") return [{id:"exec",label:"Exec",kind:"exec",data_type:"exec",direction:"input"},{id:"value",label:"Value",kind:"data",data_type:"any",direction:"input"}];
    return [...(node.config?.cases || []).map(value => ({id:`case:${value}`,label:String(value),kind:"exec",data_type:"exec",direction:"output"})),{id:"default",label:"Default",kind:"exec",data_type:"exec",direction:"output"}];
  }
  if (["variable.get","variable.set","variable.increment"].includes(node.type_id)) {
    const spec = variableSpec(node) || {data_type:"any",scope:"game"};
    const player = spec.scope === "player" ? [{id:"player_id",label:"Player ID",kind:"data",data_type:"player_id",direction}] : [];
    if (node.type_id === "variable.get") return direction === "input" ? player : [{id:"value",label:"Value",kind:"data",data_type:spec.data_type,direction:"output"}];
    if (direction === "input") return [{id:"exec",label:"Exec",kind:"exec",data_type:"exec",direction:"input"},...player,{id:node.type_id === "variable.set" ? "value" : "amount",label:node.type_id === "variable.set" ? "Value" : "Amount",kind:"data",data_type:spec.data_type,direction:"input"}];
    return [{id:"then",label:"Then",kind:"exec",data_type:"exec",direction:"output"},{id:"value",label:"Value",kind:"data",data_type:spec.data_type,direction:"output"}];
  }
  if (node.type_id === "data.constant" && direction === "output") return [{id:"value",label:"Value",kind:"data",data_type:node.config?.data_type || "any",direction:"output"}];
  return null;
}
function pins(node, direction){
  const dynamic = dynamicPins(node, direction);
  if (dynamic) return dynamic;
  if (direction === "input" && Array.isArray(node.resolved_input_pins)) return node.resolved_input_pins;
  if (direction === "output" && Array.isArray(node.resolved_output_pins)) return node.resolved_output_pins;
  const def = definition(node);
  return direction === "input" ? def.input_pins || [] : def.output_pins || [];
}
function nodeClass(node){
  const def = definition(node);
  if (node.type_id === "event.action") return "event";
  if (node.type_id === "blueprint.call_subgraph") return "subgraph";
  if (def.source !== "builtin") return "code";
  if (def.category === "Flow") return "flow";
  if (["Components","Entities","Cards"].includes(def.category)) return "component";
  return "";
}
function nodeProblemClasses(node){
  const problems = state.problems.filter(item => item.graph_id === state.graph?.graph_id && item.node_id === node.id);
  return [problems.some(item => item.level === "error") ? "error" : "", problems.some(item => item.code === "unreachable_node") ? "unreachable" : ""].filter(Boolean).join(" ");
}

function renderGraph(){
  if (!state.graph) return;
  $("bpTitle").textContent = state.graph.title;
  $("bpStats").textContent = `${state.graph.nodes.length} nodes • ${state.graph.connections.length} wires`;
  const nodesLayer = $("bpNodes"), commentsLayer = $("bpComments");
  nodesLayer.innerHTML = ""; commentsLayer.innerHTML = "";
  const comments = state.graph.nodes.filter(node => node.type_id === "editor.comment");
  for (const comment of comments) renderComment(comment, commentsLayer);
  for (const node of state.graph.nodes.filter(item => item.type_id !== "editor.comment")) {
    if (isHiddenByCollapsedComment(node, comments)) continue;
    const def = definition(node), el = document.createElement("div");
    const selected = state.selectedNodes.has(node.id) || (state.selected?.type === "node" && state.selected.id === node.id);
    const active = state.debugPause?.graph_id === state.graph.graph_id && state.debugPause?.node_id === node.id;
    el.className = `bp-node ${nodeClass(node)} ${selected ? "selected multi-selected" : ""} ${state.trace.has(node.id) ? "executed" : ""} ${active ? "active-debug" : ""} ${nodeProblemClasses(node)}`;
    el.dataset.nodeId = node.id;
    el.style.left = `${node.position.x}px`; el.style.top = `${node.position.y}px`;
    el.title = def.description || def.label;
    const inputHtml = pins(node,"input").map(pin => pinHtml(node,pin,"input")).join("");
    const outputHtml = pins(node,"output").map(pin => pinHtml(node,pin,"output")).join("");
    el.innerHTML = `${node.config?.breakpoint ? '<i class="breakpoint-dot" title="Breakpoint"></i>' : ""}<div class="bp-node-head"><span>${esc(node.title || def.label)}</span><small>${esc(node.type_id)}</small></div><div class="bp-pin-columns"><div class="bp-pin-list">${inputHtml}</div><div class="bp-pin-list">${outputHtml}</div></div><div class="bp-node-config">${esc(configSummary(node))}</div>`;
    el.addEventListener("click", event => { if (!event.target.closest(".bp-pin")) selectNode(node.id, event.shiftKey || event.ctrlKey || event.metaKey); });
    el.addEventListener("dblclick", () => {
      if (node.type_id === "blueprint.call_subgraph" && node.config?.graph_id) openSubgraph(node.config.graph_id);
    });
    el.querySelector(".bp-node-head").addEventListener("pointerdown", event => startNodeDrag(event,node,el));
    nodesLayer.appendChild(el);
  }
  bindPins();
  requestAnimationFrame(drawWires);
  renderInspector();
  updateUndoButtons();
  renderBreadcrumb();
}
function configSummary(node){
  const config = {...(node.config || {})};
  delete config.breakpoint; delete config._group;
  const text = JSON.stringify(config);
  return text === "{}" ? definition(node).category : text;
}
function pinHtml(node,pin,direction){
  const pending = state.pendingPin && state.pendingPin.nodeId === node.id && state.pendingPin.pinId === pin.id ? "pending" : "";
  return `<div class="bp-pin ${direction} ${pin.kind} ${pending}" data-node="${esc(node.id)}" data-pin="${esc(pin.id)}" data-direction="${direction}" data-kind="${pin.kind}" data-type="${esc(pin.data_type)}"><i class="bp-dot" style="border-color:${pin.kind === "exec" ? "#fff" : typeColor(pin.data_type)}"></i><span>${esc(pin.label || pin.id)} <small>${esc(pin.data_type)}</small></span></div>`;
}
function renderComment(comment, layer){
  const cfg = comment.config || {}, el = document.createElement("div");
  const selected = state.selected?.type === "node" && state.selected.id === comment.id;
  const width = Number(cfg.width || 420), height = cfg.collapsed ? 42 : Number(cfg.height || 220);
  el.className = `bp-comment ${selected ? "selected" : ""}`;
  el.dataset.nodeId = comment.id; el.style.left = `${comment.position.x}px`; el.style.top = `${comment.position.y}px`; el.style.width = `${width}px`; el.style.height = `${height}px`; el.style.borderColor = cfg.color || "rgba(255,210,80,.55)";
  el.innerHTML = `<div class="bp-comment-head"><span>${esc(comment.title || "Comment")}</span><button class="mini-btn comment-collapse">${cfg.collapsed ? "＋" : "−"}</button></div>${cfg.collapsed ? "" : `<div class="bp-comment-body">${esc(cfg.text || "")}</div><i class="bp-comment-resize"></i>`}`;
  el.addEventListener("click", event => { if (!event.target.closest("button")) selectNode(comment.id,false); });
  el.querySelector(".bp-comment-head").addEventListener("pointerdown", event => startCommentDrag(event,comment,el));
  el.querySelector(".comment-collapse").addEventListener("click", event => { event.stopPropagation(); recordHistory(); comment.config.collapsed = !comment.config.collapsed; renderGraph(); });
  el.querySelector(".bp-comment-resize")?.addEventListener("pointerdown", event => startCommentResize(event,comment,el));
  layer.appendChild(el);
}
function isHiddenByCollapsedComment(node, comments){
  return comments.some(comment => {
    if (!comment.config?.collapsed) return false;
    const width = Number(comment.config.width || 420), height = Number(comment.config.height || 220);
    return node.position.x >= comment.position.x && node.position.x <= comment.position.x + width && node.position.y >= comment.position.y && node.position.y <= comment.position.y + height;
  });
}
function bindPins(){ qsa(".bp-pin").forEach(el => el.addEventListener("click", event => {event.stopPropagation(); pinClick(el);})); }
function pinClick(el){
  const pin = {nodeId:el.dataset.node,pinId:el.dataset.pin,direction:el.dataset.direction,kind:el.dataset.kind,dataType:el.dataset.type};
  if (pin.direction === "output") { state.pendingPin = pin; renderGraph(); return; }
  if (!state.pendingPin) return toast("اول یک Pin خروجی انتخاب کن.",false);
  if (state.pendingPin.kind !== pin.kind) return toast("Exec فقط به Exec و Data فقط به Data وصل می‌شود.",false);
  if (pin.kind === "data" && !compatible(state.pendingPin.dataType,pin.dataType)) return toast(`نوع ناسازگار: ${state.pendingPin.dataType} → ${pin.dataType}`,false);
  connectPins(state.pendingPin,pin); state.pendingPin = null; renderGraph();
}
function connectPins(source,target){
  recordHistory();
  state.graph.connections = state.graph.connections.filter(connection => !(connection.kind === target.kind && connection.target_node_id === target.nodeId && connection.target_pin_id === target.pinId));
  state.graph.connections.push({id:`wire_${Date.now()}_${Math.random().toString(36).slice(2,6)}`,kind:target.kind,source_node_id:source.nodeId,source_pin_id:source.pinId,target_node_id:target.nodeId,target_pin_id:target.pinId});
  toast("اتصال ساخته شد.");
}
function pinCenter(nodeId,pinId,direction){
  const dot = qs(`.bp-pin[data-node="${CSS.escape(nodeId)}"][data-pin="${CSS.escape(pinId)}"][data-direction="${direction}"] .bp-dot`);
  if (!dot) return null;
  const world = $("bpWorld").getBoundingClientRect(), rect = dot.getBoundingClientRect();
  return {x:(rect.left-world.left+rect.width/2)/state.zoom,y:(rect.top-world.top+rect.height/2)/state.zoom};
}
function drawWires(){
  if (!state.graph) return;
  const svg = $("bpWires"); svg.innerHTML = "";
  for (const connection of state.graph.connections) {
    const a = pinCenter(connection.source_node_id,connection.source_pin_id,"output"), b = pinCenter(connection.target_node_id,connection.target_pin_id,"input");
    if (!a || !b) continue;
    const sourceNode = state.graph.nodes.find(node => node.id === connection.source_node_id), sourcePin = sourceNode ? pins(sourceNode,"output").find(pin => pin.id === connection.source_pin_id) : null;
    const dx = Math.max(65,Math.abs(b.x-a.x)*.45), path = document.createElementNS("http://www.w3.org/2000/svg","path");
    path.setAttribute("d",`M ${a.x} ${a.y} C ${a.x+dx} ${a.y}, ${b.x-dx} ${b.y}, ${b.x} ${b.y}`);
    const executed = state.trace.has(connection.source_node_id) && state.trace.has(connection.target_node_id);
    path.setAttribute("class",`bp-wire ${connection.kind} ${state.selected?.type === "wire" && state.selected.id === connection.id ? "selected" : ""} ${executed ? "executed" : ""}`);
    path.dataset.type = sourcePin?.data_type || "any"; path.style.pointerEvents = "stroke";
    path.addEventListener("click", event => {event.stopPropagation();selectWire(connection.id);});
    svg.appendChild(path);
  }
}

function selectNode(nodeId,multi=false){
  if (!multi) state.selectedNodes.clear();
  if (multi && state.selectedNodes.has(nodeId)) state.selectedNodes.delete(nodeId); else state.selectedNodes.add(nodeId);
  state.selected = {type:"node",id:nodeId}; $("bpDelete").disabled = false; renderGraph();
}
function selectWire(wireId){ state.selected = {type:"wire",id:wireId}; state.selectedNodes.clear(); $("bpDelete").disabled=false; renderGraph(); }
function clearSelection(){ state.selected=null;state.selectedNodes.clear();state.pendingPin=null;$("bpDelete").disabled=true;renderGraph(); }
function startNodeDrag(event,node,element){
  event.preventDefault(); event.stopPropagation();
  if (!state.selectedNodes.has(node.id)) selectNode(node.id,event.shiftKey||event.ctrlKey||event.metaKey);
  recordHistory();
  element.setPointerCapture(event.pointerId);
  const ids = [...state.selectedNodes], starts = new Map(ids.map(id => {const n=state.graph.nodes.find(item=>item.id===id);return[id,{x:n.position.x,y:n.position.y}];}));
  const start = {x:event.clientX,y:event.clientY};
  const move = ev => {
    const dx=(ev.clientX-start.x)/state.zoom,dy=(ev.clientY-start.y)/state.zoom;
    ids.forEach(id=>{const n=state.graph.nodes.find(item=>item.id===id),p=starts.get(id);n.position.x=Math.max(0,p.x+dx);n.position.y=Math.max(0,p.y+dy);const el=qs(`.bp-node[data-node-id="${CSS.escape(id)}"]`);if(el){el.style.left=`${n.position.x}px`;el.style.top=`${n.position.y}px`;}});
    drawWires();
  };
  const up = ()=>{window.removeEventListener("pointermove",move);window.removeEventListener("pointerup",up);markDirty();};
  window.addEventListener("pointermove",move);window.addEventListener("pointerup",up,{once:true});
}
function nodesInsideComment(comment){
  const w=Number(comment.config?.width||420),h=Number(comment.config?.height||220);
  return state.graph.nodes.filter(node=>node.id!==comment.id&&node.type_id!=="editor.comment"&&node.position.x>=comment.position.x&&node.position.x<=comment.position.x+w&&node.position.y>=comment.position.y&&node.position.y<=comment.position.y+h);
}
function startCommentDrag(event,comment,element){
  if (event.target.closest("button")) return;
  event.preventDefault();recordHistory();selectNode(comment.id,false);element.setPointerCapture(event.pointerId);
  const children=nodesInsideComment(comment),childStarts=new Map(children.map(node=>[node.id,{...node.position}]));const start={x:event.clientX,y:event.clientY,cx:comment.position.x,cy:comment.position.y};
  const move=ev=>{const dx=(ev.clientX-start.x)/state.zoom,dy=(ev.clientY-start.y)/state.zoom;comment.position.x=Math.max(0,start.cx+dx);comment.position.y=Math.max(0,start.cy+dy);children.forEach(node=>{const p=childStarts.get(node.id);node.position.x=p.x+dx;node.position.y=p.y+dy;});renderGraph();};
  const up=()=>{window.removeEventListener("pointermove",move);markDirty();};window.addEventListener("pointermove",move);window.addEventListener("pointerup",up,{once:true});
}
function startCommentResize(event,comment,element){
  event.preventDefault();event.stopPropagation();recordHistory();const start={x:event.clientX,y:event.clientY,w:Number(comment.config.width||420),h:Number(comment.config.height||220)};
  const move=ev=>{comment.config.width=Math.max(180,start.w-(ev.clientX-start.x)/state.zoom);comment.config.height=Math.max(100,start.h+(ev.clientY-start.y)/state.zoom);renderGraph();};
  const up=()=>{window.removeEventListener("pointermove",move);markDirty();};window.addEventListener("pointermove",move);window.addEventListener("pointerup",up,{once:true});
}
function deleteSelected(){
  if (!state.graph || !state.selected) return;
  recordHistory();
  if (state.selected.type === "wire") state.graph.connections = state.graph.connections.filter(item=>item.id!==state.selected.id);
  else {
    const ids = state.selectedNodes.size ? new Set(state.selectedNodes) : new Set([state.selected.id]);
    state.graph.nodes = state.graph.nodes.filter(node=>!ids.has(node.id));
    state.graph.connections = state.graph.connections.filter(wire=>!ids.has(wire.source_node_id)&&!ids.has(wire.target_node_id));
  }
  state.selected=null;state.selectedNodes.clear();$("bpDelete").disabled=true;renderGraph();
}
function copySelected(){
  if (!state.graph || !state.selectedNodes.size) return;
  const ids=new Set(state.selectedNodes);
  state.clipboard={nodes:clone(state.graph.nodes.filter(node=>ids.has(node.id))),connections:clone(state.graph.connections.filter(wire=>ids.has(wire.source_node_id)&&ids.has(wire.target_node_id)))};
  toast(`${ids.size} Node کپی شد.`);
}
function paste(){
  if (!state.clipboard || !state.graph) return;
  recordHistory();const map=new Map(),stamp=Date.now().toString(36);state.selectedNodes.clear();
  for(const old of state.clipboard.nodes){const node=clone(old),id=`${old.id}_${stamp}_${map.size+1}`;map.set(old.id,id);node.id=id;node.position.x+=45;node.position.y+=45;state.graph.nodes.push(node);state.selectedNodes.add(id);}
  for(const old of state.clipboard.connections){state.graph.connections.push({...clone(old),id:`wire_${stamp}_${Math.random().toString(36).slice(2,6)}`,source_node_id:map.get(old.source_node_id),target_node_id:map.get(old.target_node_id)});}
  state.selected={type:"node",id:[...state.selectedNodes][0]};renderGraph();
}
function createCommentFromSelection(){
  if (!state.selectedNodes.size) return toast("اول چند Node را انتخاب کن.",false);
  const nodes=state.graph.nodes.filter(node=>state.selectedNodes.has(node.id));const minX=Math.min(...nodes.map(n=>n.position.x))-35,minY=Math.min(...nodes.map(n=>n.position.y))-55,maxX=Math.max(...nodes.map(n=>n.position.x+250))+35,maxY=Math.max(...nodes.map(n=>n.position.y+150))+35;
  recordHistory();const id=`comment_${Date.now()}`;state.graph.nodes.unshift({id,type_id:"editor.comment",title:"New Comment",position:{x:minX,y:minY},config:{text:"توضیح این بخش",color:"#e4b94f",width:maxX-minX,height:maxY-minY,collapsed:false}});selectNode(id,false);renderGraph();
}

function addNode(typeId, position = state.contextPosition, config = {}){
  if (!state.graph) return null;
  const def=definition(typeId);recordHistory();const id=`${typeId.replace(/[^a-z0-9]+/gi,"_")}_${Date.now().toString(36)}`;
  const node={id,type_id:typeId,title:def.label,position:{x:Math.max(0,position.x),y:Math.max(0,position.y)},config:clone(config)};
  state.graph.nodes.push(node);state.recentNodes=[typeId,...state.recentNodes.filter(item=>item!==typeId)].slice(0,12);localStorage.setItem("bp-recent-nodes",JSON.stringify(state.recentNodes));selectNode(id,false);renderProjectTree();renderGraph();return node;
}
function addNodeAndAutoConnect(typeId,position){
  const source=state.contextCompatiblePin,node=addNode(typeId,position);if(!source||!node)return;
  const target=pins(node,"input").find(pin=>pin.kind===source.kind&&(pin.kind==="exec"||compatible(source.dataType,pin.data_type)));
  if(target) connectPins(source,{nodeId:node.id,pinId:target.id,kind:target.kind,dataType:target.data_type});state.pendingPin=null;renderGraph();
}
function toggleFavorite(typeId){state.favorites=state.favorites.includes(typeId)?state.favorites.filter(item=>item!==typeId):[...state.favorites,typeId];localStorage.setItem("bp-favorite-nodes",JSON.stringify(state.favorites));renderContextResults();renderProjectTree();}

function renderInspector(){
  const box=$("bpInspector"),docs=$("bpNodeDocs"),kind=$("inspectorKind");docs.innerHTML="";
  if (!state.selected){box.className="inspector-body empty-state";box.textContent="یک Node، Wire، Variable یا Component را انتخاب کن.";kind.textContent="—";return;}
  box.className="inspector-body";
  if(state.selected.type==="wire"){
    const wire=state.graph.connections.find(item=>item.id===state.selected.id);kind.textContent="Wire";
    box.innerHTML=wire?`<div class="inspector-grid"><div class="inspector-section"><h3>${esc(wire.kind)} connection</h3><code>${esc(wire.source_node_id)}.${esc(wire.source_pin_id)} → ${esc(wire.target_node_id)}.${esc(wire.target_pin_id)}</code></div><button class="button danger full" id="inspectorDeleteWire">حذف Wire</button></div>`:"";
    $("inspectorDeleteWire")?.addEventListener("click",deleteSelected);return;
  }
  const node=state.graph.nodes.find(item=>item.id===state.selected.id);if(!node)return;const def=definition(node);kind.textContent=def.category;
  if(node.type_id==="editor.comment"){
    box.innerHTML=`<label>عنوان<input id="insTitle" value="${esc(node.title||"")}"></label><label>متن<textarea id="insCommentText">${esc(node.config?.text||"")}</textarea></label><label>رنگ<input id="insCommentColor" type="color" value="${esc(node.config?.color||"#e4b94f")}"></label><label class="check"><input id="insCollapsed" type="checkbox" ${node.config?.collapsed?"checked":""}> Collapse</label>`;
    bindSimpleInspector(node);return;
  }
  const configFields=renderConfigFields(node,def.config_schema||{});
  box.innerHTML=`<div class="inspector-section"><h3>Node</h3><label>عنوان<input id="insTitle" value="${esc(node.title||def.label)}"></label><label>Node ID<input value="${esc(node.id)}" disabled></label><label>Type<input value="${esc(node.type_id)}" disabled></label><label class="check"><input id="insBreakpoint" type="checkbox" ${node.config?.breakpoint?"checked":""}> Breakpoint</label></div><div class="inspector-section"><h3>Config</h3><div id="insConfig">${configFields}</div></div><div class="inspector-section"><button class="button ghost full" id="syncActionButton" ${node.type_id==="event.action"?"":"hidden"}>ساخت/همگام‌سازی Action</button><button class="button ghost full" id="renameNodeId">Rename Node ID</button><button class="button danger full" id="insDelete">حذف Node</button></div>`;
  $("insTitle").oninput=event=>{recordHistoryOnce();node.title=event.target.value;renderGraph();};
  $("insBreakpoint").onchange=event=>{recordHistory();node.config.breakpoint=event.target.checked;renderGraph();};
  bindConfigFields(node,def.config_schema||{});
  $("insDelete").onclick=deleteSelected;$("renameNodeId").onclick=()=>renameNodeId(node);
  $("syncActionButton")?.addEventListener("click",()=>syncActionFromEvent(node));
  docs.innerHTML=`<strong>${esc(def.label)}</strong><p>${esc(def.description||"برای این Node توضیحی ثبت نشده است.")}</p><small>Source: ${esc(def.source||"builtin")}</small>`;
}
let inspectorHistoryRecorded=false;function recordHistoryOnce(){if(!inspectorHistoryRecorded){recordHistory();inspectorHistoryRecorded=true;setTimeout(()=>inspectorHistoryRecorded=false,400);}}
function bindSimpleInspector(node){
  $("insTitle").oninput=e=>{recordHistoryOnce();node.title=e.target.value;renderGraph();};$("insCommentText").oninput=e=>{recordHistoryOnce();node.config.text=e.target.value;renderGraph();};$("insCommentColor").oninput=e=>{recordHistoryOnce();node.config.color=e.target.value;renderGraph();};$("insCollapsed").onchange=e=>{recordHistory();node.config.collapsed=e.target.checked;renderGraph();};
}
function renderConfigFields(node,schema){
  const keys=new Set([...Object.keys(schema||{}),...Object.keys(node.config||{}).filter(key=>!["breakpoint","_group"].includes(key))]);
  if(!keys.size)return'<div class="empty-state">Config ندارد.</div>';
  return [...keys].map(key=>{const spec=schema[key]||{type:"string"},value=node.config?.[key]??spec.default??"";return configFieldHtml(key,spec,value);}).join("");
}
function optionsForConfig(type,spec){
  if(type==="graph")return (state.package?.graphs||[]).map(item=>[item.graph_id,item.title||item.graph_id]);
  if(type==="variable")return (state.package?.variables||[]).map(item=>[item.id,`${item.label} (${item.scope})`]);
  if(type==="phase")return Object.keys(state.package?.phase_turns||{}).map(id=>[id,id]);
  if(type==="action")return (state.package?.actions||[]).map(item=>[item.id,item.label||item.id]);
  if(["component","dice","deck","card","piece","board","zone","token","counter"].includes(type))return (state.components.components||[]).filter(item=>type==="component"||item.component_type===type).map(item=>[item.component_id,`${item.label} · ${item.component_type}`]);
  if(type==="enum")return (spec.values||[]).map(value=>[value,value]);
  return null;
}
function configFieldHtml(key,spec,value){
  const type=spec.type||"string",options=optionsForConfig(type,spec);
  if(type==="bool")return`<label>${esc(key)}<input data-config="${esc(key)}" data-config-type="bool" type="checkbox" ${value?"checked":""}></label>`;
  if(options)return`<label>${esc(key)}<select data-config="${esc(key)}" data-config-type="${esc(type)}"><option value="">—</option>${options.map(([v,l])=>`<option value="${esc(v)}" ${String(v)===String(value)?"selected":""}>${esc(l)}</option>`).join("")}</select></label>`;
  if(type.startsWith("list")||type==="dict")return`<label>${esc(key)}<textarea data-config="${esc(key)}" data-config-type="json">${esc(JSON.stringify(value??(type==="dict"?{}:[]),null,2))}</textarea></label>`;
  return`<label>${esc(key)}<input data-config="${esc(key)}" data-config-type="${esc(type)}" type="${["int","float"].includes(type)?"number":"text"}" value="${esc(value)}"></label>`;
}
function bindConfigFields(node,schema){
  qsa("[data-config]",$("insConfig")).forEach(input=>input.addEventListener("change",()=>{
    recordHistory();const key=input.dataset.config,type=input.dataset.configType;let value=input.type==="checkbox"?input.checked:input.value;
    try{if(type==="int")value=Number.parseInt(value||0,10);else if(type==="float")value=Number(value||0);else if(type==="json")value=JSON.parse(value||"null");}catch(error){return toast(`JSON نامعتبر برای ${key}`,false);}
    node.config=node.config||{};node.config[key]=value;renderGraph();
  }));
}
function renameNodeId(node){
  const next=prompt("Node ID جدید:",node.id);if(!next||next===node.id)return;if(state.graph.nodes.some(item=>item.id===next))return toast("این Node ID وجود دارد.",false);recordHistory();const old=node.id;node.id=next;state.graph.connections.forEach(wire=>{if(wire.source_node_id===old)wire.source_node_id=next;if(wire.target_node_id===old)wire.target_node_id=next;});state.selected={type:"node",id:next};state.selectedNodes=new Set([next]);renderGraph();
}
async function syncActionFromEvent(node){
  const actionId=prompt("Action ID:",node.config?.action_id||state.graph.graph_id);if(!actionId)return;const turnId=prompt("در کدام Turn فعال شود؟",Object.keys(state.package.turn_actions||{})[0]||"play_turn");if(!turnId)return;const guards=(prompt("Guardها با کاما:","actor_joined,current_player")||"").split(",").map(v=>v.trim()).filter(Boolean);
  const pkg=clone(state.package),existing=(pkg.actions||[]).find(item=>item.id===actionId);const spec={id:actionId,label:prompt("عنوان Action:",existing?.label||actionId)||actionId,graph_id:state.graph.graph_id,guard_ids:guards,input_specs:existing?.input_specs||[]};
  if(existing)Object.assign(existing,spec);else pkg.actions.push(spec);pkg.turn_actions[turnId]=[...new Set([...(pkg.turn_actions[turnId]||[]),actionId])];node.config.action_id=actionId;await savePackageData(pkg,"Action created from Event Node");renderGraph();
}

function renderProjectTree(){
  if(!state.package)return;const query=$("bpProjectSearch").value.trim().toLowerCase();const match=text=>!query||String(text).toLowerCase().includes(query);const sections=[];
  const section=(title,icon,items)=>{const filtered=items.filter(item=>match(item.search||item.label));if(!filtered.length)return;sections.push(`<div class="tree-section"><div class="tree-section-title">${icon} ${esc(title)}</div><div class="tree-items">${filtered.map(item=>item.html).join("")}</div></div>`);};
  section("Game Settings","⚙",[{label:"settings",html:`<div class="tree-item" data-open-package><span>Package Settings</span></div>`}]);
  section("Phases","◈",Object.entries(state.package.phase_turns||{}).map(([id,turn])=>({label:id,html:`<div class="tree-item" data-package-kind="phase" data-id="${esc(id)}"><span>${esc(id)}</span><small>${esc(turn||"—")}</small></div>`})));
  section("Turns","↻",Object.entries(state.package.turn_actions||{}).map(([id,actions])=>({label:id,html:`<div class="tree-item" data-package-kind="turn" data-id="${esc(id)}"><span>${esc(id)}</span><small>${actions.length}</small></div>`})));
  section("Actions","⚡",(state.package.actions||[]).map(action=>({label:action.id,html:`<div class="tree-item" data-action-id="${esc(action.id)}"><span>${esc(action.label||action.id)}</span><small>${esc(action.id)}</small></div>`})));
  section("Graphs","⬡",(state.package.graphs||[]).map(graph=>({label:graph.graph_id,html:`<div class="tree-item ${state.graph?.graph_id===graph.graph_id?"active":""}" data-graph-id="${esc(graph.graph_id)}"><span>${esc(graph.title||graph.graph_id)}</span><small>${graph.node_count||0}</small></div>`})));
  section("Variables","𝑥",(state.package.variables||[]).map(variable=>({label:variable.id,html:`<div class="tree-item" draggable="true" data-drag-kind="variable" data-variable-id="${esc(variable.id)}"><span>${esc(variable.label||variable.id)}</span><div class="tree-item-actions"><button data-var-get="${esc(variable.id)}">Get</button><button data-var-set="${esc(variable.id)}">Set</button></div></div>`})));
  section("Components","♟",(state.components.components||[]).map(component=>({label:component.component_id,html:`<div class="tree-item" draggable="true" data-drag-kind="component" data-component-id="${esc(component.component_id)}"><span>${esc(component.label)}</span><div class="tree-item-actions"><button data-comp-ref="${esc(component.component_id)}">Ref</button><button data-comp-spawn="${esc(component.component_id)}">Spawn</button></div></div>`})));
  section("Templates","▦",state.templates.map(template=>({label:template.title,html:`<div class="tree-item" draggable="true" data-drag-kind="template" data-template-id="${esc(template.id)}"><span>${esc(template.title)}</span><small>${esc(template.category)}</small></div>`})));
  section("Assets","▧",state.assets.map(asset=>({label:asset.name,html:`<div class="tree-item" data-asset-url="${esc(asset.url)}"><span>${esc(asset.name)}</span><small>${Math.round(asset.size/1024)}KB</small></div>`})).concat([{label:"upload",html:`<div class="tree-item" id="assetUploadItem"><span>＋ Upload Image</span></div>`}]));
  section("Favorite Nodes","★",state.favorites.map(typeId=>({label:typeId,html:`<div class="tree-item" data-node-type="${esc(typeId)}"><span>${esc(definition(typeId).label)}</span></div>`})));
  section("Recent Nodes","◷",state.recentNodes.map(typeId=>({label:typeId,html:`<div class="tree-item" data-node-type="${esc(typeId)}"><span>${esc(definition(typeId).label)}</span></div>`})));
  $("bpProjectTree").innerHTML=sections.join("");bindProjectTree();
}
function bindProjectTree(){
  qsa("[data-graph-id]").forEach(el=>el.onclick=()=>loadGraph(el.dataset.graphId));
  qsa("[data-open-package],[data-package-kind],[data-action-id]").forEach(el=>el.onclick=()=>openPackageDrawer());
  qsa("[data-var-get]").forEach(btn=>btn.onclick=e=>{e.stopPropagation();addNode("variable.get",nextCanvasPosition(),{variable_id:btn.dataset.varGet});});
  qsa("[data-var-set]").forEach(btn=>btn.onclick=e=>{e.stopPropagation();addNode("variable.set",nextCanvasPosition(),{variable_id:btn.dataset.varSet});});
  qsa("[data-component-id]").forEach(el=>el.onclick=()=>{state.selectedComponentId=el.dataset.componentId;setMode("components");renderComponents();});
  qsa("[data-comp-ref]").forEach(btn=>btn.onclick=e=>{e.stopPropagation();addNode("component.ref",nextCanvasPosition(),{component_id:btn.dataset.compRef});});
  qsa("[data-comp-spawn]").forEach(btn=>btn.onclick=e=>{e.stopPropagation();addNode("component.spawn",nextCanvasPosition(),{component_id:btn.dataset.compSpawn});});
  qsa("[data-node-type]").forEach(el=>{el.draggable=true;el.dataset.dragKind="node";el.onclick=()=>addNode(el.dataset.nodeType,nextCanvasPosition());});
  qsa("[data-template-id]").forEach(el=>el.onclick=()=>insertTemplate(el.dataset.templateId,nextCanvasPosition()));
  qsa("[data-drag-kind]").forEach(el=>el.addEventListener("dragstart",event=>{
    event.dataTransfer.setData("application/x-boardgame-ide",JSON.stringify({
      kind:el.dataset.dragKind,
      variable_id:el.dataset.variableId,
      component_id:el.dataset.componentId,
      template_id:el.dataset.templateId,
      node_type:el.dataset.nodeType,
    }));
    event.dataTransfer.effectAllowed="copy";
  }));
  qsa("[data-asset-url]").forEach(el=>el.onclick=()=>{navigator.clipboard?.writeText(location.origin+el.dataset.assetUrl);toast("URL Asset کپی شد.");});
  $("assetUploadItem")?.addEventListener("click",uploadAsset);
}
function nextCanvasPosition(){const viewport=$("bpViewport");return{x:(viewport.scrollLeft+viewport.clientWidth/2)/state.zoom,y:(viewport.scrollTop+viewport.clientHeight/2)/state.zoom};}
async function uploadAsset(){
  const input=document.createElement("input");input.type="file";input.accept="image/*";input.onchange=async()=>{if(!input.files[0])return;const form=new FormData();form.append("file",input.files[0]);try{const d=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/assets`,{method:"POST",body:form});state.assets.push(d.asset);renderProjectTree();toast("Asset آپلود شد.");}catch(error){toast(error.message,false);}};input.click();
}

function renderBreadcrumb(){
  const items=[{graph_id:"__game__",title:state.package?.title||currentGameId()},...state.navigation,{graph_id:state.graph?.graph_id,title:state.graph?.title||state.graph?.graph_id}].filter((item,index,array)=>item.graph_id&&array.findIndex(x=>x.graph_id===item.graph_id)===index);
  $("bpBreadcrumb").innerHTML=items.map((item,index)=>`<button class="crumb ${index===items.length-1?"current":""}" data-crumb="${esc(item.graph_id)}">${esc(item.title)}</button>${index<items.length-1?"<span>›</span>":""}`).join("");
  qsa("[data-crumb]").forEach(btn=>btn.onclick=()=>{if(btn.dataset.crumb==="__game__")return;const index=state.navigation.findIndex(item=>item.graph_id===btn.dataset.crumb);if(index>=0)state.navigation=state.navigation.slice(0,index);loadGraph(btn.dataset.crumb,false);});
}
async function openSubgraph(graphId){if(state.graph)state.navigation.push({graph_id:state.graph.graph_id,title:state.graph.title});await loadGraph(graphId,false);}

function contextMenuOpen(event){
  if(state.mode!=="design"&&state.mode!=="debug")return;event.preventDefault();const viewport=$("bpViewport"),rect=viewport.getBoundingClientRect();state.contextPosition={x:(event.clientX-rect.left+viewport.scrollLeft)/state.zoom,y:(event.clientY-rect.top+viewport.scrollTop)/state.zoom};state.contextCompatiblePin=state.pendingPin;const menu=$("bpContextMenu");menu.hidden=false;menu.style.left=`${Math.min(event.clientX,window.innerWidth-350)}px`;menu.style.top=`${Math.min(event.clientY,window.innerHeight-450)}px`;$("contextNodeSearch").value="";renderContextResults();$("contextNodeSearch").focus();}
function renderContextResults(){
  const query=$("contextNodeSearch").value.trim().toLowerCase();let defs=[...state.nodeTypes.values()].filter(def=>def.type_id!=="editor.comment");const source=state.contextCompatiblePin;
  if(source)defs=defs.filter(def=>(def.input_pins||[]).some(pin=>pin.kind===source.kind&&(pin.kind==="exec"||compatible(source.dataType,pin.data_type))));
  defs=defs.filter(def=>!query||`${def.label} ${def.type_id} ${def.category}`.toLowerCase().includes(query)).slice(0,80);
  $("contextNodeResults").innerHTML=defs.map(def=>`<div class="context-node" data-context-type="${esc(def.type_id)}"><button class="mini-btn favorite-star" data-favorite="${esc(def.type_id)}">${state.favorites.includes(def.type_id)?"★":"☆"}</button><strong>${esc(def.label)}</strong><small>${esc(def.category)} · ${esc(def.type_id)}</small></div>`).join("");
  qsa("[data-context-type]").forEach(el=>el.onclick=event=>{if(event.target.closest("[data-favorite]"))return;addNodeAndAutoConnect(el.dataset.contextType,state.contextPosition);closeContextMenu();});
  qsa("[data-favorite]").forEach(btn=>btn.onclick=event=>{event.stopPropagation();toggleFavorite(btn.dataset.favorite);});
}
function closeContextMenu(){$("bpContextMenu").hidden=true;state.contextCompatiblePin=null;}

function wire(kind,source,sourcePin,target,targetPin="exec"){
  return {id:`wire_${Date.now()}_${Math.random().toString(36).slice(2,7)}`,kind,source_node_id:source,source_pin_id:sourcePin,target_node_id:target,target_pin_id:targetPin};
}
function insertTemplate(templateId,position=nextCanvasPosition()){
  if(!state.graph)return;
  const x=position.x,y=position.y,added=[],connections=[];
  const make=(typeId,dx,dy,config={})=>{
    if(!state.nodeTypes.has(typeId))return null;
    const node=addNode(typeId,{x:x+dx,y:y+dy},config);if(node)added.push(node);return node;
  };
  recordHistory();
  if(templateId==="dice_action"){
    const die=(state.components.components||[]).find(item=>item.component_type==="dice");
    const roll=make("dice.roll",0,0,{component_id:die?.component_id||""});
    const next=make("state.next_turn",300,0);
    if(roll&&next)connections.push(wire("exec",roll.id,"then",next.id));
  }else if(templateId==="draw_card"){
    const deck=(state.components.components||[]).find(item=>item.component_type==="deck");
    const ref=make("component.ref",0,130,{component_id:deck?.component_id||""});
    const draw=make("deck.draw",300,0);
    const next=make("state.next_turn",620,0);
    if(ref&&draw)connections.push(wire("data",ref.id,"entity_id",draw.id,"deck_id"));
    if(draw&&next)connections.push(wire("exec",draw.id,"then",next.id));
  }else if(templateId==="simultaneous_vote"){
    const wait=make("wait.all_players",0,0,{action_id:"vote_player",alive_only:true});
    const done=make("graph.output",340,0);
    if(wait&&done)connections.push(wire("exec",wait.id,"then",done.id));
  }else if(templateId==="turn_loop"){
    const branch=make("flow.branch",0,0);
    const end=make("state.end_game",330,-100);
    const next=make("state.next_turn",330,120);
    if(branch&&end)connections.push(wire("exec",branch.id,"true",end.id));
    if(branch&&next)connections.push(wire("exec",branch.id,"false",next.id));
  }else if(templateId==="standard_lobby"){
    toast("Lobby استاندارد هنگام ساخت بازی جدید از قبل تولید می‌شود.");return;
  }
  state.graph.connections.push(...connections);
  state.selectedNodes=new Set(added.map(node=>node.id));
  renderGraph();markDirty();toast("Template وارد Graph شد.");
}
function canvasDrop(event){
  event.preventDefault();
  let payload;try{payload=JSON.parse(event.dataTransfer.getData("application/x-boardgame-ide")||"{}");}catch(_){return;}
  const viewport=$("bpViewport"),rect=viewport.getBoundingClientRect();
  const position={x:(event.clientX-rect.left+viewport.scrollLeft)/state.zoom,y:(event.clientY-rect.top+viewport.scrollTop)/state.zoom};
  if(payload.kind==="variable"){
    const mode=(prompt("Get یا Set؟","Get")||"Get").toLowerCase();
    addNode(mode.startsWith("s")?"variable.set":"variable.get",position,{variable_id:payload.variable_id});
  }else if(payload.kind==="component"){
    const mode=(prompt("Reference یا Spawn؟","Reference")||"Reference").toLowerCase();
    addNode(mode.startsWith("s")?"component.spawn":"component.ref",position,{component_id:payload.component_id});
  }else if(payload.kind==="template")insertTemplate(payload.template_id,position);
  else if(payload.kind==="node")addNode(payload.node_type,position);
}

function autoLayout(){
  if(!state.graph)return;recordHistory();const nodes=state.graph.nodes.filter(node=>node.type_id!=="editor.comment"),entry=nodes.find(node=>["event.action","graph.input"].includes(node.type_id));const level=new Map();if(entry){level.set(entry.id,0);const queue=[entry.id];while(queue.length){const id=queue.shift(),l=level.get(id);state.graph.connections.filter(w=>w.kind==="exec"&&w.source_node_id===id).forEach(w=>{if(!level.has(w.target_node_id)){level.set(w.target_node_id,l+1);queue.push(w.target_node_id);}});}}const groups=new Map();nodes.forEach(node=>{const l=level.get(node.id)??99;if(!groups.has(l))groups.set(l,[]);groups.get(l).push(node);});[...groups.entries()].sort((a,b)=>a[0]-b[0]).forEach(([l,items],columnIndex)=>items.forEach((node,row)=>{node.position.x=90+columnIndex*330;node.position.y=90+row*210;}));renderGraph();}
function alignSelected(axis){const nodes=selectedNodeObjects();if(nodes.length<2)return;recordHistory();const target=Math.min(...nodes.map(node=>node.position[axis]));nodes.forEach(node=>node.position[axis]=target);renderGraph();}
function distributeSelected(axis){const nodes=selectedNodeObjects();if(nodes.length<3)return;recordHistory();nodes.sort((a,b)=>a.position[axis]-b.position[axis]);const min=nodes[0].position[axis],max=nodes[nodes.length-1].position[axis],step=(max-min)/(nodes.length-1);nodes.forEach((node,index)=>node.position[axis]=min+step*index);renderGraph();}
function selectedNodeObjects(){return state.graph.nodes.filter(node=>state.selectedNodes.has(node.id));}
function fit(){
  if(!state.graph?.nodes.length)return;const xs=state.graph.nodes.map(n=>n.position.x),ys=state.graph.nodes.map(n=>n.position.y),minX=Math.max(0,Math.min(...xs)-80),minY=Math.max(0,Math.min(...ys)-80);$("bpViewport").scrollTo({left:minX,top:minY,behavior:"smooth"});
}
function setZoom(value){state.zoom=Math.max(.35,Math.min(1.8,value));$("bpWorld").style.transform=`scale(${state.zoom})`;$("bpZoomLabel").textContent=`${Math.round(state.zoom*100)}%`;requestAnimationFrame(drawWires);}

function setMode(mode){
  state.mode=mode;qsa(".mode-tab").forEach(btn=>btn.classList.toggle("active",btn.dataset.mode===mode));qsa(".workspace-pane").forEach(pane=>pane.classList.remove("active"));
  $(mode==="components"?"bpComponentWorkspace":mode==="play"?"bpPlayWorkspace":"bpGraphWorkspace").classList.add("active");$("bpDebugBar").hidden=mode!=="debug";qsa(".design-tools").forEach(el=>el.style.visibility=["design","debug"].includes(mode)?"visible":"hidden");
  if(mode==="components")renderComponents();if(mode==="play")refreshPlayFrame();if(mode==="debug"){pollDebugStatus();trace();}
}

async function loadGames(preferredGame=null,preferredGraph=null){
  const data=await api("/api/blueprints");state.games=data.blueprints||[];const select=$("bpGame");select.innerHTML=state.games.map(game=>`<option value="${esc(game.game_id)}">${esc(game.title)}</option>`).join("");if(preferredGame&&state.games.some(game=>game.game_id===preferredGame))select.value=preferredGame;await loadPackage(select.value,preferredGraph);
}
async function loadPackage(gameId,preferredGraph=null){
  const [packageData,assetData,templateData]=await Promise.all([
    api(`/api/blueprint/${encodeURIComponent(gameId)}`),
    api(`/api/blueprint/${encodeURIComponent(gameId)}/assets`).catch(()=>({assets:[]})),
    api(`/api/blueprint-templates`).catch(()=>({templates:[]})),
  ]);
  state.package=packageData.blueprint;state.nodeTypes=new Map((state.package.node_types||[]).map(item=>[item.type_id,item]));state.components=clone(state.package.component_library||{version:"1.0",components:[]});state.assets=assetData.assets||[];state.templates=templateData.templates||[];state.problems=state.package.problems||[];state.navigation=[];state.selectedComponentId=state.components.components?.[0]?.component_id||null;
  const graphSelect=$("bpGraph");graphSelect.innerHTML=(state.package.graphs||[]).map(graph=>`<option value="${esc(graph.graph_id)}">${esc(graph.title)} · ${esc(graph.kind)}</option>`).join("");const graphId=preferredGraph&&state.package.graphs.some(g=>g.graph_id===preferredGraph)?preferredGraph:state.package.graphs?.[0]?.graph_id;if(graphId){graphSelect.value=graphId;await loadGraph(graphId,false);}renderProjectTree();renderProblems();renderComponents();
}
async function loadGraph(graphId,push=false){
  if(push&&state.graph)state.navigation.push({graph_id:state.graph.graph_id,title:state.graph.title});const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/graph/${encodeURIComponent(graphId)}`);state.graph=data.graph;state.nodeTypes=new Map((data.graph.node_types||state.package.node_types||[]).map(item=>[item.type_id,item]));state.selected=null;state.selectedNodes.clear();state.pendingPin=null;state.trace.clear();state.history=[];state.future=[];state.draftDirty=false;$("bpGraph").value=graphId;renderGraph();renderProjectTree();maybeRestoreDraft();refreshProblems();log(`Loaded graph ${graphId}`);
}
async function saveGraph(){
  if(!state.graph)return;const message=prompt("توضیح این نسخه:","Blueprint graph update")||"Blueprint graph update";const payload=clone(state.graph);delete payload.node_types;delete payload.package_meta;delete payload.validation_errors;payload.save_message=message;const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/graph/${encodeURIComponent(state.graph.graph_id)}`,{method:"POST",body:JSON.stringify(payload)});clearLocalDraft();state.draftDirty=false;$("bpStatus").textContent="ذخیره شد";toast(data.message);await loadPackage(currentGameId(),state.graph.graph_id);
}
async function refreshProblems(){const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/problems`);state.problems=data.problems||[];renderProblems();renderGraph();}
function refreshClientProblems(){
  if(!state.graph)return;const server=state.problems.filter(item=>item.graph_id!==state.graph.graph_id||!["client_required_pin","client_duplicate_node"].includes(item.code));const client=[];const ids=state.graph.nodes.map(n=>n.id);if(new Set(ids).size!==ids.length)client.push({level:"error",code:"client_duplicate_node",message:"Node ID تکراری وجود دارد.",graph_id:state.graph.graph_id});state.problems=[...server,...client];renderProblems();
}
function renderProblems(){
  $("problemCount").textContent=String(state.problems.length);$("bpProblems").innerHTML=state.problems.length?state.problems.map((item,index)=>`<div class="problem-item" data-problem-index="${index}"><span class="problem-level ${esc(item.level)}">${esc(item.level)}</span><span>${esc(item.message)}</span><code>${esc(item.graph_id||item.item_id||"")}</code></div>`).join(""):'<div class="empty-state">خطایی پیدا نشد.</div>';
  qsa("[data-problem-index]").forEach(el=>el.onclick=()=>locateProblem(state.problems[Number(el.dataset.problemIndex)]));
}
async function locateProblem(problem){if(problem.graph_id&&problem.graph_id!==state.graph?.graph_id)await loadGraph(problem.graph_id);if(problem.node_id){selectNode(problem.node_id,false);const node=state.graph.nodes.find(n=>n.id===problem.node_id);if(node)$("bpViewport").scrollTo({left:Math.max(0,node.position.x-200),top:Math.max(0,node.position.y-160),behavior:"smooth"});}}
async function trace(){const data=await api("/api/blueprint-trace");state.trace.clear();state.nestedTrace.clear();const walk=report=>{if(!report)return;if(report.graph_id===state.graph?.graph_id)(report.visited_nodes||[]).forEach(id=>state.trace.add(id));(report.nested_reports||[]).forEach(walk);(report.resumed_reports||[]).forEach(walk);};walk(data.trace);renderGraph();}

function openPackageDrawer(){$("bpPackagePanel").hidden=false;renderPackageEditor();}
function closePackageDrawer(){$("bpPackagePanel").hidden=true;}
function renderPackageEditor(){
  const p=state.package;if(!p)return;const variables=(p.variables||[]).map(v=>packageRow("variable",v)).join(""),phases=Object.entries(p.phase_turns||{}).map(([id,turn])=>packageRow("phase",{id,turn})).join(""),turns=Object.entries(p.turn_actions||{}).map(([id,actions])=>packageRow("turn",{id,actions})).join(""),actions=(p.actions||[]).map(a=>packageRow("action",a)).join("");
  $("bpPackageEditor").innerHTML=`<div class="bp-package-grid"><section class="bp-package-section"><h3>General</h3><label>Title<input id="pkgTitle" value="${esc(p.title)}"></label><label>Version<input id="pkgVersion" value="${esc(p.version)}"></label><label>Initial Phase<input id="pkgInitial" value="${esc(p.initial_phase_id)}"></label><label>Game defaults<textarea id="pkgGameDefaults">${esc(JSON.stringify(p.game_defaults||{},null,2))}</textarea></label><label>Player defaults<textarea id="pkgPlayerDefaults">${esc(JSON.stringify(p.player_defaults||{},null,2))}</textarea></label></section><section class="bp-package-section"><h3>Variables</h3><div id="pkgVariables">${variables}</div><button class="button ghost add-pkg" data-kind="variable">+ Variable</button></section><section class="bp-package-section"><h3>Phases</h3><div id="pkgPhases">${phases}</div><button class="button ghost add-pkg" data-kind="phase">+ Phase</button></section><section class="bp-package-section"><h3>Turns</h3><div id="pkgTurns">${turns}</div><button class="button ghost add-pkg" data-kind="turn">+ Turn</button></section><section class="bp-package-section" style="grid-column:1/-1"><h3>Actions</h3><div id="pkgActions">${actions}</div><button class="button ghost add-pkg" data-kind="action">+ Action</button></section></div>`;bindPackageRows();
}
function packageRow(kind,item){
  if(kind==="variable")return`<div class="bp-editor-row variable-row"><input data-k="id" value="${esc(item.id)}"><input data-k="label" value="${esc(item.label||item.id)}"><select data-k="data_type">${["any","bool","int","float","string","player_id","entity","list[any]"].map(v=>`<option ${item.data_type===v?"selected":""}>${v}</option>`).join("")}</select><select data-k="scope">${["game","player","turn","local"].map(v=>`<option ${item.scope===v?"selected":""}>${v}</option>`).join("")}</select><input data-k="default" value="${esc(JSON.stringify(item.default??null))}"><label><input type="checkbox" data-k="private" ${item.private?"checked":""}>private</label><button class="button danger row-remove">×</button></div>`;
  if(kind==="phase")return`<div class="bp-editor-row phase-row"><input data-k="id" value="${esc(item.id)}"><input data-k="turn" value="${esc(item.turn||"")}"><button class="button danger row-remove">×</button></div>`;
  if(kind==="turn")return`<div class="bp-editor-row turn-row"><input data-k="id" value="${esc(item.id)}"><input data-k="actions" value="${esc((item.actions||[]).join(", "))}"><button class="button danger row-remove">×</button></div>`;
  return`<div class="bp-editor-row action-row"><input data-k="id" value="${esc(item.id)}"><input data-k="label" value="${esc(item.label||item.id)}"><select data-k="graph_id">${(state.package.graphs||[]).map(g=>`<option value="${esc(g.graph_id)}" ${g.graph_id===item.graph_id?"selected":""}>${esc(g.graph_id)}</option>`).join("")}</select><input data-k="guards" value="${esc((item.guard_ids||[]).join(", "))}"><textarea data-k="inputs">${esc(JSON.stringify(item.input_specs||[],null,2))}</textarea><button class="button danger row-remove">×</button></div>`;
}
function bindPackageRows(){qsa(".row-remove",$("bpPackageEditor")).forEach(btn=>btn.onclick=()=>btn.closest(".bp-editor-row").remove());qsa(".add-pkg",$("bpPackageEditor")).forEach(btn=>btn.onclick=()=>addPackageRow(btn.dataset.kind));}
function addPackageRow(kind){const target=$(kind==="variable"?"pkgVariables":kind==="phase"?"pkgPhases":kind==="turn"?"pkgTurns":"pkgActions"),wrap=document.createElement("div");wrap.innerHTML=packageRow(kind,kind==="variable"?{id:"new_variable",label:"New Variable",data_type:"any",scope:"game",default:null}:kind==="phase"?{id:"new_phase",turn:""}:kind==="turn"?{id:"new_turn",actions:[]}:{id:"new_action",label:"New Action",graph_id:state.graph?.graph_id||state.package.graphs[0]?.graph_id,guard_ids:[],input_specs:[]});target.appendChild(wrap.firstElementChild);bindPackageRows();}
function rowValue(row,key){const el=qs(`[data-k="${key}"]`,row);return el?.type==="checkbox"?el.checked:el?.value;}
function collectPackageForm(){
  const variables=qsa(".variable-row").map(row=>({id:rowValue(row,"id"),label:rowValue(row,"label"),data_type:rowValue(row,"data_type"),scope:rowValue(row,"scope"),default:JSON.parse(rowValue(row,"default")||"null"),private:rowValue(row,"private")}));const phase_turns={};qsa(".phase-row").forEach(row=>phase_turns[rowValue(row,"id")]=rowValue(row,"turn")||null);const turn_actions={};qsa(".turn-row").forEach(row=>turn_actions[rowValue(row,"id")]=(rowValue(row,"actions")||"").split(",").map(v=>v.trim()).filter(Boolean));const actions=qsa(".action-row").map(row=>({id:rowValue(row,"id"),label:rowValue(row,"label"),graph_id:rowValue(row,"graph_id"),guard_ids:(rowValue(row,"guards")||"").split(",").map(v=>v.trim()).filter(Boolean),input_specs:JSON.parse(rowValue(row,"inputs")||"[]")}));return{game_id:state.package.game_id,title:$("pkgTitle").value,version:$("pkgVersion").value,initial_phase_id:$("pkgInitial").value,game_defaults:JSON.parse($("pkgGameDefaults").value||"{}"),player_defaults:JSON.parse($("pkgPlayerDefaults").value||"{}"),variables,phase_turns,turn_actions,actions};
}
async function savePackage(){try{await savePackageData(collectPackageForm(),prompt("توضیح نسخه Package:","Package update")||"Package update");closePackageDrawer();}catch(error){toast(error.message,false);}}
async function savePackageData(body,message){body.save_message=message;const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/package`,{method:"POST",body:JSON.stringify(body)});toast(data.message);await loadPackage(currentGameId(),state.graph?.graph_id);}
async function refactor(){const kind=prompt("نوع: variable / action / phase / turn / graph / component","variable");if(!kind)return;const oldId=prompt("شناسه فعلی:");if(!oldId)return;const newId=prompt("شناسه جدید:");if(!newId)return;if(!confirm(`تمام Referenceهای ${oldId} به ${newId} تغییر کنند؟`))return;const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/refactor`,{method:"POST",body:JSON.stringify({kind,old_id:oldId,new_id:newId})});toast(data.message);await loadPackage(currentGameId(),kind==="graph"&&state.graph?.graph_id===oldId?newId:state.graph?.graph_id);}

async function createGraph(){const graphId=prompt("Graph ID:","new_graph");if(!graphId)return;const title=prompt("عنوان:",graphId)||graphId;const kind=prompt("action / procedure / function","procedure")||"procedure";const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/graph`,{method:"POST",body:JSON.stringify({graph_id:graphId,title,kind})});toast(data.message);await loadPackage(currentGameId(),graphId.replace(/[^a-zA-Z0-9_]+/g,"_"));}

/* Component Workshop */
const componentTypes=["board","zone","piece","card","deck","dice","token","counter","marker","tile"];
function renderComponents(){
  if(!state.components)return;renderComponentFilters();renderComponentList();const selected=componentSpec(state.selectedComponentId);renderComponentForm(selected);renderComponentPreview(selected);renderProjectTree();
}
function renderComponentFilters(){$("componentTypeFilter").innerHTML=["all",...componentTypes].map(type=>`<button class="${state.componentFilter===type?"active":""}" data-component-filter="${type}">${type}</button>`).join("");qsa("[data-component-filter]").forEach(btn=>btn.onclick=()=>{state.componentFilter=btn.dataset.componentFilter;renderComponents();});}
function renderComponentList(){const query=$("componentSearch").value.trim().toLowerCase();const items=(state.components.components||[]).filter(item=>(state.componentFilter==="all"||item.component_type===state.componentFilter)&&(!query||`${item.label} ${item.component_id} ${item.component_type}`.toLowerCase().includes(query)));$("componentList").innerHTML=items.length?items.map(item=>`<div class="component-list-item ${item.component_id===state.selectedComponentId?"active":""}" data-component-select="${esc(item.component_id)}"><div><span>${esc(item.label)}</span><small>${esc(item.component_id)}</small></div><span class="badge">${esc(item.component_type)}</span></div>`).join(""):'<div class="empty-state">المانی وجود ندارد.</div>';qsa("[data-component-select]").forEach(el=>el.onclick=()=>{state.selectedComponentId=el.dataset.componentSelect;renderComponents();});}
function defaultComponent(type){const id=`${type}_${Date.now().toString(36)}`;const base={component_id:id,component_type:type,label:`New ${type}`,quantity:1,spawn_on_start:true,prototype_only:false,owner:null,zone_id:null,board_id:null,placement:{x:10,y:10,width:type==="card"?14:10,height:type==="card"?22:10,rotation:0,z_index:1},appearance:{background:type==="card"?"#ead8ae":"#315a78",color:type==="card"?"#162033":"#ffffff",image_url:"",icon:type==="dice"?"🎲":""},properties:{},tags:[],private_to:[],faces:type==="dice"?Array.from({length:6},(_,i)=>({label:String(i+1),value:i+1,icon:String(i+1),weight:1})):[],deck_cards:[],notes:""};if(type==="board")base.appearance.aspect_ratio=1.45;if(type==="card")base.prototype_only=true;if(type==="counter")base.properties.value=0;return base;}
function addComponent(){const type=prompt(`نوع المان:\n${componentTypes.join(", ")}`,"board");if(!type||!componentTypes.includes(type))return toast("نوع نامعتبر است.",false);const item=defaultComponent(type);state.components.components.push(item);state.selectedComponentId=item.component_id;renderComponents();markComponentsDirty();}
function markComponentsDirty(){$("bpStatus").textContent="Componentهای ذخیره‌نشده";}
function renderComponentForm(item){const form=$("componentForm");if(!item){form.innerHTML='<div class="empty-state wide">برای ساخت Board، Deck، Dice یا Piece روی + کلیک کن.</div>';$("componentEditorTitle").textContent="یک المان انتخاب کن";return;}$("componentEditorTitle").textContent=item.label;const boardOptions=(state.components.components||[]).filter(x=>x.component_type==="board"),zoneOptions=(state.components.components||[]).filter(x=>x.component_type==="zone");form.innerHTML=`
<label>Component ID<input data-comp="component_id" value="${esc(item.component_id)}"></label><label>نوع<select data-comp="component_type">${componentTypes.map(type=>`<option ${item.component_type===type?"selected":""}>${type}</option>`).join("")}</select></label><label>نام<input data-comp="label" value="${esc(item.label)}"></label><label>تعداد<input data-comp="quantity" type="number" min="1" value="${Number(item.quantity||1)}"></label><label>Owner<select data-comp="owner"><option value="">None</option><option value="host" ${item.owner==="host"?"selected":""}>Host</option><option value="current_player" ${item.owner==="current_player"?"selected":""}>Current Player</option></select></label><label>Board<select data-comp="board_id"><option value="">None</option>${boardOptions.map(x=>`<option value="${esc(x.component_id)}" ${item.board_id===x.component_id?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label><label>Zone<select data-comp="zone_id"><option value="">None</option>${zoneOptions.map(x=>`<option value="${esc(x.component_id)}" ${item.zone_id===x.component_id?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label><label>Tags<input data-comp="tags" value="${esc((item.tags||[]).join(", "))}"></label><label>Private User IDs<input data-comp="private_to" value="${esc((item.private_to||[]).join(", "))}" placeholder="1, 2"></label><label class="check"><input data-comp="spawn_on_start" type="checkbox" ${item.spawn_on_start?"checked":""}> Spawn on game start</label><label class="check"><input data-comp="prototype_only" type="checkbox" ${item.prototype_only?"checked":""}> Prototype only</label>
<div class="form-section"><h3>Appearance</h3><label>Background<input data-appearance="background" value="${esc(item.appearance?.background||"")}"></label><label>Text Color<input data-appearance="color" value="${esc(item.appearance?.color||"")}"></label><label>Image URL<input data-appearance="image_url" value="${esc(item.appearance?.image_url||"")}"></label><label>Icon<input data-appearance="icon" value="${esc(item.appearance?.icon||"")}"></label><label>Aspect Ratio<input data-appearance="aspect_ratio" type="number" step=".01" value="${esc(item.appearance?.aspect_ratio||1)}"></label><label>Border Color<input data-appearance="border_color" value="${esc(item.appearance?.border_color||"")}"></label></div>
<div class="form-section"><h3>Placement روی Board</h3>${["x","y","width","height","rotation","z_index"].map(key=>`<label>${key}<input data-placement="${key}" type="number" step=".1" value="${Number(item.placement?.[key]??0)}"></label>`).join("")}</div>
${componentSpecificEditor(item)}
<label class="wide">Advanced Properties JSON<textarea data-comp-json="properties">${esc(JSON.stringify(item.properties||{},null,2))}</textarea></label><label class="wide">Notes<textarea data-comp="notes">${esc(item.notes||"")}</textarea></label>
${item.component_type==="dice"?diceFacesEditor(item):""}${item.component_type==="deck"?deckCardsEditor(item):""}`;bindComponentForm(item);
}
function componentSpecificEditor(item){
  const p=item.properties||{},field=(label,key,type="text",extra="")=>`<label>${label}<input data-property="${key}" type="${type}" ${extra} value="${esc(p[key]??"")}"></label>`;
  const select=(label,key,values)=>`<label>${label}<select data-property="${key}">${values.map(value=>`<option value="${value}" ${String(p[key]??"")===value?"selected":""}>${value}</option>`).join("")}</select></label>`;
  if(item.component_type==="board")return`<div class="form-section"><h3>Board Design</h3>${select("Layout","layout",["free","grid","track","hex"])}${field("Rows","rows","number","min=1")}${field("Columns","columns","number","min=1")}${field("Snap Size","snap_size","number","min=0 step=.1")}${field("Coordinate Labels","coordinate_labels","checkbox",p.coordinate_labels?"checked":"")}</div>`;
  if(item.component_type==="zone")return`<div class="form-section"><h3>Zone Rules</h3>${select("Layout","layout",["free","stack","fan","grid","row","column"])}${select("Visibility","visibility",["public","owner","host","custom"])}${field("Capacity","capacity","number","min=0")}${field("Accepts (comma)","accepts")}</div>`;
  if(item.component_type==="card")return`<div class="form-section"><h3>Card Faces</h3>${field("Front Text","front_text")}${field("Back Text","back_text")}${field("Front Image","front_image_url")}${field("Back Image","back_image_url")}${field("Face Up","face_up","checkbox",p.face_up?"checked":"")}${field("Draggable","draggable","checkbox",p.draggable!==false?"checked":"")}</div>`;
  if(["piece","token","marker","tile"].includes(item.component_type))return`<div class="form-section"><h3>Physical Object</h3>${select("Shape","shape",["circle","square","meeple","custom"])}${field("Draggable","draggable","checkbox",p.draggable!==false?"checked":"")}${field("Selectable","selectable","checkbox",p.selectable!==false?"checked":"")}${field("Stackable","stackable","checkbox",p.stackable?"checked":"")}</div>`;
  if(item.component_type==="deck")return`<div class="form-section"><h3>Deck Behavior</h3>${select("Draw From","draw_from",["top","bottom"])}${select("Visibility","visibility",["public","owner","host","custom"])}${field("Auto Shuffle On Spawn","auto_shuffle","checkbox",p.auto_shuffle?"checked":"")}${field("Show Count","show_count","checkbox",p.show_count!==false?"checked":"")}</div>`;
  if(item.component_type==="dice")return`<div class="form-section"><h3>Dice Behavior</h3>${select("Animation","animation",["roll","flip","spin","none"])}${select("Visibility","visibility",["public","owner","host","custom"])}${field("Keep Full History","keep_history","checkbox",p.keep_history!==false?"checked":"")}</div>`;
  if(item.component_type==="counter")return`<div class="form-section"><h3>Counter</h3>${field("Initial Value","value","number")}${field("Minimum","min","number")}${field("Maximum","max","number")}${field("Step","step","number")}</div>`;
  return"";
}
function diceFacesEditor(item){return`<div class="form-section" id="diceFacesSection"><h3>وجه‌های تاس</h3><div class="wide" id="diceFaceRows">${(item.faces||[]).map((face,index)=>`<div class="face-row" data-face-index="${index}"><input data-face="label" value="${esc(face.label??"")}" placeholder="Label"><input data-face="value" value="${esc(face.value??"")}" placeholder="Value"><input data-face="icon" value="${esc(face.icon??"")}" placeholder="Icon/Image"><input data-face="weight" type="number" step=".1" value="${Number(face.weight??1)}"><button class="mini-btn danger face-remove">×</button></div>`).join("")}</div><button type="button" class="button ghost" id="addDiceFace">＋ وجه</button></div>`;}
function deckCardsEditor(item){const cards=(state.components.components||[]).filter(x=>x.component_type==="card");return`<div class="form-section"><h3>کارت‌های داخل Deck</h3><div class="wide" id="deckCardRows">${(item.deck_cards||[]).map((entry,index)=>`<div class="deck-card-row" data-deck-index="${index}"><select data-deck="card_id">${cards.map(card=>`<option value="${esc(card.component_id)}" ${entry.card_id===card.component_id?"selected":""}>${esc(card.label)}</option>`).join("")}</select><input data-deck="quantity" type="number" min="1" value="${Number(entry.quantity||1)}"><span></span><button class="mini-btn danger deck-remove">×</button></div>`).join("")}</div><button type="button" class="button ghost" id="addDeckCard">＋ کارت به Deck</button></div>`;}
function bindComponentForm(item){
  qsa("[data-comp]").forEach(input => {
    input.onchange = () => {
      const key = input.dataset.comp;
      let value = input.type === "checkbox" ? input.checked : input.value;
      if (key === "quantity") value = Math.max(1, Number(value || 1));
      if (key === "tags") value = String(value).split(",").map(v => v.trim()).filter(Boolean);
      if (key === "private_to") value = String(value).split(",").map(v => Number(v.trim())).filter(Number.isFinite);
      if (["owner", "board_id", "zone_id"].includes(key) && value === "") value = null;
      if (key === "component_id" && value !== item.component_id) {
        const old = item.component_id;
        item.component_id = value;
        state.selectedComponentId = value;
        (state.components.components || []).forEach(other => {
          if (other.zone_id === old) other.zone_id = value;
          if (other.board_id === old) other.board_id = value;
          (other.deck_cards || []).forEach(entry => {
            if (entry.card_id === old) entry.card_id = value;
          });
        });
      } else {
        item[key] = value;
      }
      renderComponentPreview(item);
      renderComponentList();
      markComponentsDirty();
    };
  });
  qsa("[data-appearance]").forEach(input => {
    input.oninput = () => {
      item.appearance = item.appearance || {};
      item.appearance[input.dataset.appearance] = input.type === "number" ? Number(input.value) : input.value;
      renderComponentPreview(item);
      markComponentsDirty();
    };
  });
  qsa("[data-placement]").forEach(input => {
    input.oninput = () => {
      item.placement = item.placement || {};
      item.placement[input.dataset.placement] = Number(input.value || 0);
      renderComponentPreview(item);
      markComponentsDirty();
    };
  });
  qsa("[data-property]").forEach(input => {
    const update = () => {
      item.properties = item.properties || {};
      let value = input.type === "checkbox" ? input.checked : input.type === "number" ? Number(input.value || 0) : input.value;
      if (input.dataset.property === "accepts") value = String(value).split(",").map(v => v.trim()).filter(Boolean);
      item.properties[input.dataset.property] = value;
      const jsonField = qs('[data-comp-json="properties"]');
      if (jsonField) jsonField.value = JSON.stringify(item.properties, null, 2);
      renderComponentPreview(item);
      markComponentsDirty();
    };
    input.addEventListener(input.type === "text" ? "input" : "change", update);
  });
  qs("[data-comp-json]")?.addEventListener("change",event=>{try{item.properties=JSON.parse(event.target.value||"{}");renderComponentPreview(item);markComponentsDirty();}catch(_){toast("Properties JSON نامعتبر است.",false);}});
  qsa(".face-row").forEach(row=>{qsa("[data-face]",row).forEach(input=>input.onchange=()=>{const index=Number(row.dataset.faceIndex),key=input.dataset.face;item.faces[index][key]=key==="weight"?Number(input.value||1):key==="value"&&/^[-+]?\d+(\.\d+)?$/.test(input.value)?Number(input.value):input.value;renderComponentPreview(item);markComponentsDirty();});qs(".face-remove",row).onclick=()=>{item.faces.splice(Number(row.dataset.faceIndex),1);renderComponents();markComponentsDirty();};});
  $("addDiceFace")?.addEventListener("click",()=>{item.faces.push({label:String(item.faces.length+1),value:item.faces.length+1,icon:String(item.faces.length+1),weight:1});renderComponents();markComponentsDirty();});
  qsa(".deck-card-row").forEach(row=>{qsa("[data-deck]",row).forEach(input=>input.onchange=()=>{const index=Number(row.dataset.deckIndex),key=input.dataset.deck;item.deck_cards[index][key]=key==="quantity"?Math.max(1,Number(input.value||1)):input.value;renderComponentPreview(item);markComponentsDirty();});qs(".deck-remove",row).onclick=()=>{item.deck_cards.splice(Number(row.dataset.deckIndex),1);renderComponents();markComponentsDirty();};});
  $("addDeckCard")?.addEventListener("click",()=>{const card=(state.components.components||[]).find(x=>x.component_type==="card");if(!card)return toast("اول یک Card Definition بساز.",false);item.deck_cards.push({card_id:card.component_id,quantity:1});renderComponents();markComponentsDirty();});
}
function renderComponentPreview(item){const box=$("componentPreview");if(!item){box.innerHTML='<div class="empty-state">Preview</div>';$("componentPreviewType").textContent="—";return;}$("componentPreviewType").textContent=item.component_type;const a=item.appearance||{},bg=a.image_url?`background-image:url('${esc(a.image_url)}')`:`background:${a.background||"#315a78"}`,content=item.component_type==="dice"?`<div class="preview-object preview-dice" style="${bg};color:${a.color||"#162038"}">${esc(item.faces?.[0]?.icon||item.faces?.[0]?.label||"🎲")}</div>`:item.component_type==="board"?`<div class="preview-board" style="${bg};aspect-ratio:${Number(a.aspect_ratio||1.45)}"><span class="preview-object" style="position:absolute;left:${item.placement?.x||10}%;top:${item.placement?.y||10}%;width:${item.placement?.width||18}%;height:${item.placement?.height||18}%">${esc(item.label)}</span></div>`:`<div class="preview-object preview-${esc(item.component_type)} ${item.component_type==="deck"?"preview-deck":""} ${item.component_type==="card"?"preview-card":""}" style="${bg};color:${a.color||"#fff"}"><strong>${esc(a.icon||item.label)}</strong><small>${esc(item.component_id)}</small></div>`;box.innerHTML=content;}
async function saveComponents(){const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/components`,{method:"POST",body:JSON.stringify({...state.components,save_message:prompt("توضیح نسخه Componentها:","Component library update")||"Component library update"})});state.components=data.library;toast(data.message);await loadPackage(currentGameId(),state.graph?.graph_id);}
function deleteComponent(){const item=componentSpec(state.selectedComponentId);if(!item||!confirm(`${item.label} حذف شود؟`))return;state.components.components=state.components.components.filter(x=>x.component_id!==item.component_id);state.selectedComponentId=state.components.components[0]?.component_id||null;renderComponents();markComponentsDirty();}
function duplicateComponent(){const item=componentSpec(state.selectedComponentId);if(!item)return;const copy=clone(item);copy.component_id=`${item.component_id}_copy`;copy.label=`${item.label} Copy`;state.components.components.push(copy);state.selectedComponentId=copy.component_id;renderComponents();markComponentsDirty();}
function addSelectedComponentNode(kind){const item=componentSpec(state.selectedComponentId);if(!item)return toast("المانی انتخاب نشده.",false);setMode("design");addNode(kind==="ref"?"component.ref":"component.spawn",nextCanvasPosition(),{component_id:item.component_id});}

/* Play & Debug */
async function createPlayGame(){const count=Number($("playPlayerCount").value||2);const data=await api("/api/game/create",{method:"POST",body:JSON.stringify({game_type:currentGameId(),player_count:count,auto_join:true,debug_enabled:true})});toast(data.message,data.ok);$("playViewer").innerHTML=Array.from({length:count},(_,i)=>`<option value="${i+1}">Player ${i+1}</option>`).join("");refreshPlayFrame();}
function refreshPlayFrame(){$("playFrame").src=`/miniapp?user_id=${encodeURIComponent($("playViewer").value||1)}&t=${Date.now()}`;}
async function resetPlay(){await api("/api/game/reset",{method:"POST",body:"{}"});refreshPlayFrame();}
async function setDebugEnabled(enabled){const data=await api("/api/blueprint-debug/control",{method:"POST",body:JSON.stringify({enabled})});state.debugEnabled=Boolean(data.control?.enabled);$("bpDebugState").textContent=state.debugEnabled?"Debug فعال؛ Breakpointها اجرا را متوقف می‌کنند.":"Debugger غیرفعال";}
async function pollDebugStatus(){if(state.mode!=="debug")return;try{const data=await api("/api/blueprint-debug/status");state.debugEnabled=data.enabled;state.debugPause=data.pause;$("bpDebugState").textContent=data.pause?`Paused: ${data.pause.graph_id}.${data.pause.node_id}`:data.enabled?"Debug فعال؛ در انتظار Breakpoint":"Debugger غیرفعال";if(data.pause?.graph_id&&data.pause.graph_id!==state.graph?.graph_id)await loadGraph(data.pause.graph_id);renderGraph();}catch(_){}setTimeout(pollDebugStatus,700);}
async function resumeDebug(mode){const data=await api("/api/blueprint-debug/resume",{method:"POST",body:JSON.stringify({mode})});state.debugPause=data.pause;toast(mode==="continue"?"ادامه اجرا":"یک مرحله اجرا شد");await trace();renderGraph();}

/* History / tests */
async function loadHistory(){const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/history`);$("bpHistory").innerHTML=(data.history||[]).map(item=>`<div class="history-item" data-history-file="${esc(item.file)}"><span>${new Date(item.timestamp).toLocaleString("fa-IR")}</span><span>${esc(item.message)}<small>${esc(item.kind)} · ${esc(item.item_id)}</small></span><div><button class="mini-btn history-view">View</button><button class="mini-btn history-restore">Restore</button></div></div>`).join("")||'<div class="empty-state">هنوز نسخه‌ای ذخیره نشده.</div>';qsa("[data-history-file]").forEach(row=>{qs(".history-view",row).onclick=async()=>{const d=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/history/${encodeURIComponent(row.dataset.historyFile)}`);showBottom("console");log(`History ${row.dataset.historyFile}`,d.record.data);};qs(".history-restore",row).onclick=async()=>{if(!confirm("این نسخه بازیابی شود؟"))return;const d=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/history/${encodeURIComponent(row.dataset.historyFile)}/restore`,{method:"POST",body:"{}"});toast(d.message);await loadPackage(currentGameId(),state.graph?.graph_id);};});}
async function runTestLab(){const data=await api(`/api/blueprint/${encodeURIComponent(currentGameId())}/test-lab`,{method:"POST",body:"{}"});$("bpTests").innerHTML=(data.tests||[]).map(test=>`<div class="test-item"><span>${test.passed?"✅ PASS":"❌ FAIL"}</span><strong>${esc(test.id)}</strong><pre>${esc(test.details?JSON.stringify(test.details,null,2):"")}</pre></div>`).join("");toast(data.message,data.ok);}
function showBottom(tab){state.bottomTab=tab;qsa("[data-bottom]").forEach(btn=>btn.classList.toggle("active",btn.dataset.bottom===tab));qsa(".bottom-content").forEach(content=>content.classList.remove("active"));$(`bottom${tab[0].toUpperCase()+tab.slice(1)}`).classList.add("active");if(tab==="history")loadHistory();}

/* New game */
function slugifyGameId(value){const source=String(value||"").trim(),latin=source.toLowerCase().replace(/[^a-z0-9_]+/g,"_").replace(/_+/g,"_").replace(/^_+|_+$/g,"");if(latin.length>=3)return /^[a-z]/.test(latin)?latin:`game_${latin}`;let hash=2166136261;for(const ch of source){hash^=ch.codePointAt(0);hash=Math.imul(hash,16777619);}return`game_${(hash>>>0).toString(36)}`;}
function openNewGameModal(){$("bpNewGameModal").hidden=false;$("bpNewGameForm").reset();delete $("newGameId").dataset.manual;$("newGameMin").value=2;$("newGameMax").value=8;$("newGameAutoJoin").checked=true;$("newGameTitle").focus();}
function closeNewGameModal(){$("bpNewGameModal").hidden=true;}
async function submitNewGame(event){event.preventDefault();const button=$("bpCreateGameSubmit");button.disabled=true;try{const body={title:$("newGameTitle").value.trim(),game_id:$("newGameId").value.trim(),template_id:$("newGameTemplate").value,min_players:Number($("newGameMin").value),max_players:Number($("newGameMax").value),auto_join_host:$("newGameAutoJoin").checked,description:$("newGameDescription").value.trim()};const data=await api("/api/blueprint-games",{method:"POST",body:JSON.stringify(body)});closeNewGameModal();toast(data.message);await loadGames(data.created.game_id,"join_game");}catch(error){toast(error.message,false);}finally{button.disabled=false;}}

function openContextForPendingPin(){const outputEl=state.pendingPin?qs(`.bp-pin[data-node="${CSS.escape(state.pendingPin.nodeId)}"][data-pin="${CSS.escape(state.pendingPin.pinId)}"]`):null;if(!outputEl)return;const rect=outputEl.getBoundingClientRect();contextMenuOpen({preventDefault(){},clientX:rect.right+10,clientY:rect.top});}

function bindEvents(){
  $("bpGame").onchange=()=>loadPackage(currentGameId()).catch(error=>toast(error.message,false));$("bpGraph").onchange=()=>loadGraph($("bpGraph").value).catch(error=>toast(error.message,false));$("bpSave").onclick=()=>saveGraph().catch(error=>toast(error.message,false));$("bpUndo").onclick=undo;$("bpRedo").onclick=redo;$("bpCopy").onclick=copySelected;$("bpPaste").onclick=paste;$("bpAutoLayout").onclick=autoLayout;$("bpFit").onclick=fit;$("bpAlignLeft").onclick=()=>alignSelected("x");$("bpAlignTop").onclick=()=>alignSelected("y");$("bpDistributeH").onclick=()=>distributeSelected("x");$("bpDistributeV").onclick=()=>distributeSelected("y");$("bpGroup").onclick=createCommentFromSelection;$("bpDelete").onclick=deleteSelected;$("bpRefreshProject").onclick=()=>loadPackage(currentGameId(),state.graph?.graph_id);$("bpProjectSearch").oninput=renderProjectTree;$("bpNewGraph").onclick=()=>createGraph().catch(error=>toast(error.message,false));$("bpTogglePackage").onclick=openPackageDrawer;$("bpClosePackage").onclick=closePackageDrawer;qs("[data-close-drawer]").onclick=closePackageDrawer;$("bpSavePackage").onclick=()=>savePackage();$("bpRefactor").onclick=()=>refactor().catch(error=>toast(error.message,false));
  qsa(".mode-tab").forEach(btn=>btn.onclick=()=>setMode(btn.dataset.mode));$("bpViewport").addEventListener("contextmenu",contextMenuOpen);$("bpViewport").addEventListener("click",event=>{if(event.target===$("bpViewport")||event.target===$("bpWorld"))clearSelection();closeContextMenu();});$("bpViewport").addEventListener("dragover",event=>{event.preventDefault();event.dataTransfer.dropEffect="copy";});$("bpViewport").addEventListener("drop",canvasDrop);$("contextNodeSearch").oninput=renderContextResults;document.addEventListener("click",event=>{if(!event.target.closest("#bpContextMenu")&&!event.target.closest(".bp-pin"))closeContextMenu();});
  $("bpViewport").addEventListener("wheel",event=>{if(event.ctrlKey){event.preventDefault();setZoom(state.zoom+(event.deltaY<0?.1:-.1));}},{passive:false});
  $("componentSearch").oninput=renderComponentList;$("componentAdd").onclick=addComponent;$("componentSave").onclick=()=>saveComponents().catch(error=>toast(error.message,false));$("componentDelete").onclick=deleteComponent;$("componentDuplicate").onclick=duplicateComponent;$("componentAddRefNode").onclick=()=>addSelectedComponentNode("ref");$("componentAddSpawnNode").onclick=()=>addSelectedComponentNode("spawn");
  $("playCreateGame").onclick=()=>createPlayGame().catch(error=>toast(error.message,false));$("playRefresh").onclick=refreshPlayFrame;$("playViewer").onchange=refreshPlayFrame;$("playReset").onclick=()=>resetPlay().catch(error=>toast(error.message,false));qsa("[data-device]").forEach(btn=>btn.onclick=()=>{qsa("[data-device]").forEach(x=>x.classList.toggle("active",x===btn));$("playDevice").className=`device-frame ${btn.dataset.device}`;});
  $("bpDebugEnable").onclick=()=>setDebugEnabled(true).catch(error=>toast(error.message,false));$("bpDebugContinue").onclick=()=>resumeDebug("continue").catch(error=>toast(error.message,false));$("bpDebugStepInto").onclick=()=>resumeDebug("step_into").catch(error=>toast(error.message,false));$("bpDebugStepOver").onclick=()=>resumeDebug("step_over").catch(error=>toast(error.message,false));$("bpDebugStop").onclick=()=>setDebugEnabled(false).catch(error=>toast(error.message,false));
  qsa("[data-bottom]").forEach(btn=>btn.onclick=()=>showBottom(btn.dataset.bottom));$("bpCollapseBottom").onclick=()=>{const panel=$("bpBottomPanel"),collapsed=!panel.classList.contains("collapsed");panel.classList.toggle("collapsed",collapsed);document.querySelector(".ide-shell")?.classList.toggle("bottom-collapsed",collapsed);$("bpCollapseBottom").textContent=collapsed?"⌃":"⌄";requestAnimationFrame(()=>{drawWires();});};$("historyRefresh").onclick=()=>loadHistory();$("runTests").onclick=()=>runTestLab().catch(error=>toast(error.message,false));
  $("bpNewGame").onclick=openNewGameModal;$("bpCloseNewGame").onclick=closeNewGameModal;$("bpCancelNewGame").onclick=closeNewGameModal;qs("[data-close-new-game]").onclick=closeNewGameModal;$("bpNewGameForm").onsubmit=submitNewGame;$("newGameTitle").oninput=()=>{if(!$("newGameId").dataset.manual)$("newGameId").value=slugifyGameId($("newGameTitle").value);};$("newGameId").oninput=()=>$("newGameId").dataset.manual="1";
  window.addEventListener("resize",drawWires);window.addEventListener("message",event=>{if(event.data?.type==="boardgame-action-complete"&&state.mode==="debug")pollDebugStatus();});
  document.addEventListener("keydown",event=>{const editing=["INPUT","TEXTAREA","SELECT"].includes(document.activeElement.tagName);if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="s"){event.preventDefault();saveGraph().catch(error=>toast(error.message,false));}else if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="z"){event.preventDefault();event.shiftKey?redo():undo();}else if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="y"){event.preventDefault();redo();}else if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="c"&&!editing){event.preventDefault();copySelected();}else if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="v"&&!editing){event.preventDefault();paste();}else if(event.key==="Delete"&&!editing)deleteSelected();else if(event.key===" "&&state.pendingPin&&!editing){event.preventDefault();openContextForPendingPin();}else if(event.key==="Escape"){state.pendingPin=null;closeContextMenu();renderGraph();}});
}

async function init(){bindEvents();setZoom(1);updateUndoButtons();setInterval(()=>fetch("/api/blueprint/tick",{method:"POST"}).catch(()=>{}),1000);await loadGames();showBottom("problems");}
document.addEventListener("DOMContentLoaded",()=>init().catch(error=>{toast(error.message,false);log("Initialization failed",error.message);}));
