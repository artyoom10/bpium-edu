// Trusted, local Streamlit component. Only node IDs, coordinates and links cross the bridge.
export default function ({parentElement: root, data, setStateValue}) {
  const panel = root.querySelector(".board");
  const names = data.labels;
  const ids = Object.keys(names);
  const exits = {start:["start"],read:["read"],gate:["yes","no"],assign:[],review:[]};
  const titles = {start:"Далее",read:"Далее",yes:"Да",no:"Нет"};
  const wide = {start:[0,40], read:[28,40], gate:[57,40], assign:[100,2], review:[100,84]};
  const narrow = {start:[45,0], read:[45,30], gate:[45,60], assign:[0,100], review:[100,100]};
  const chooseGrid = () => panel.clientWidth < 740 ? narrow : wide;
  const make = (tag, cls, text) => {
    const node = document.createElement(tag);
    node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const button = (cls, label, action) => {
    const b = make("button", cls, label);
    b.type = "button";
    b.onclick = action;
    return b;
  };
  const status = root.querySelector(".notice");
  const tools = root.querySelector(".palette");
  const canvas = root.querySelector(".canvas");
  const edges = root.querySelector("svg");
  const stack = structuredClone(data.history);
  function adapt(graph) {
    if(graph.mobile !== (chooseGrid()===narrow)){
      graph.mobile=chooseGrid()===narrow;
      for(const id of Object.keys(graph.positions))graph.positions[id]=chooseGrid()[id];
    }
    return graph;
  }
  let graph = adapt(structuredClone(data.graph));
  let selected = null;
  let nodes = {};
  const commit = (next, action = "edit") => {
    if (action==="edit") {
      stack.previous.push(graph);
      if (stack.previous.length > 30) stack.previous.shift();
      stack.next.length = 0;
    }
    selected = null;
    graph = adapt(next);
    render();
    setStateValue("graph",{...graph,action});
  };
  function history(from,to) {
    if (!from.length) return;
    to.push(graph);
    commit(from.pop(),from===stack.previous?"undo":"redo");
  }
  function position(node, coords) {
    node.style.left = (canvas.clientWidth-node.offsetWidth)*coords[0]/100+"px";
    node.style.top = (canvas.clientHeight-node.offsetHeight)*coords[1]/100+"px";
  }
  const clamp = (n) => Math.round(Math.min(100,Math.max(0,n)));
  function point(e, node) {
    const r=canvas.getBoundingClientRect();
    const w=node?.offsetWidth||145, h=node?.offsetHeight||88;
    return [clamp((e.clientX-r.left-w/2)*100/(r.width-w)),
            clamp((e.clientY-r.top-h/2)*100/(r.height-h))];
  }
  function draw() {
    edges.querySelectorAll("path.route").forEach(el=>el.remove());
    const r=canvas.getBoundingClientRect();
    for(const [port,id] of Object.entries(graph.links)){
      const handle=canvas.querySelector('[data-port="'+port+'"]');
      if(!handle||!nodes[id])continue;
      const a=handle.getBoundingClientRect(), b=nodes[id].getBoundingClientRect();
      const vertical=chooseGrid()===narrow;
      const x=vertical?a.left+a.width/2-r.left:a.right-r.left;
      const y=vertical?a.bottom-r.top:a.top+a.height/2-r.top;
      const X=vertical?b.left+b.width/2-r.left:b.left-r.left-2;
      const Y=vertical?b.top-r.top-2:b.top+b.height/2-r.top;
      const dx=vertical?0:35, dy=vertical?32:0;
      const path=document.createElementNS("http://www.w3.org/2000/svg","path");
      path.setAttribute("class","route");
      path.setAttribute("d",`M${x} ${y} C${x+dx} ${y+dy},${X-dx} ${Y-dy},${X} ${Y}`);
      path.setAttribute("marker-end","url(#tip)");
      edges.append(path);
    }
  }
  function place(id,coords) {
    if(!ids.includes(id))return;
    const next=structuredClone(graph);
    next.positions[id]=coords;
    commit(next);
  }
  function connect(id) {
    if(!selected||id==="start")return;
    const next=structuredClone(graph);
    next.links[selected]=id;
    commit(next);
  }
  function render() {
    tools.replaceChildren();
    canvas.querySelectorAll(".node").forEach(el=>el.remove());
    nodes={};
    for (const id of ids) {
      if(id==="start")continue;
      const b=button("tool","+ "+names[id],()=>place(id,chooseGrid()[id]));
      b.disabled=!!graph.positions[id];
      b.draggable=!b.disabled;
      b.ondragstart=e=>e.dataTransfer.setData("text/plain",id);
      tools.append(b);
    }
    const undo=button("undo","Отменить",()=>history(stack.previous,stack.next));
    const redo=button("undo","Вернуть",()=>history(stack.next,stack.previous));
    undo.disabled=!stack.previous.length;
    redo.disabled=!stack.next.length;
    tools.append(undo,redo,button("undo","Выровнять",()=>{
      const next=structuredClone(graph);
      for(const id of Object.keys(next.positions)) next.positions[id]=chooseGrid()[id];
      commit(next);
    }));
    status.textContent=selected ? "Выберите блок назначения. Повторный клик по выходу отменит выбор." :
      "Добавьте блоки кликом или перетащите их. Выберите выход, затем название следующего блока.";
    for (const [id,coords] of Object.entries(graph.positions)) {
      const node=make("div","node "+id+(data.highlight===id?" current":""));
      node.dataset.node=id;
      const bar=make("div","bar");
      const label=button("name",names[id],()=>connect(id));
      let moving=false;
      label.onpointerdown=e=>{
        if(selected||e.button!==0)return;
        label.setPointerCapture(e.pointerId);
        const x=e.clientX,y=e.clientY;
        label.onpointermove=t=>{
          if(!moving&&Math.hypot(t.clientX-x,t.clientY-y)<5)return;
          moving=true;position(node,point(t,node));draw();
        };
        label.onpointerup=t=>{
          label.onpointermove=null;
          if(moving)place(id,point(t,node));
        };
        label.onpointercancel=()=>{label.onpointermove=null;position(node,coords);draw()};
      };
      bar.append(label);
      if(id!=="start"){
        const remove=button("remove","×",()=>{
          const next=structuredClone(graph);
          delete next.positions[id];
          for(const [key,value] of Object.entries(next.links)){
            if(value===id||exits[id].includes(key))delete next.links[key];
          }
          commit(next);
        });
        remove.setAttribute("aria-label","Убрать блок "+names[id]);
        bar.append(remove);
      }
      node.append(bar);
      const row=make("div","ports");
      for(const port of exits[id]){
        const b=button("port",titles[port]+" →",()=>{
          selected=selected===port?null:port;
          render();
        });
        b.dataset.port=port;
        b.setAttribute("aria-pressed",String(selected===port));
        b.setAttribute("aria-label",names[id]+" · "+titles[port]);
        row.append(b);
      }
      if(!exits[id].length)row.append(make("span","end","Изменить заявку"));
      node.append(row);
      canvas.append(node);
      nodes[id]=node;
      position(node,coords || chooseGrid()[id]);
    }
    draw();
  }
  canvas.ondragover=e=>e.preventDefault();
  canvas.ondrop=e=>{
    e.preventDefault();
    const id=e.dataTransfer.getData("text/plain");
    if(ids.includes(id)&&!Object.hasOwn(graph.positions,id))place(id,point(e));
  };
  render();
  let grid=chooseGrid();
  const observer=new ResizeObserver(()=>{
    const next=chooseGrid();
    for(const [id,node] of Object.entries(nodes)){
      if(grid!==next)graph.positions[id]=next[id];
      position(node,graph.positions[id]);
    }
    grid=next;graph.mobile=grid===narrow;draw();
  });
  observer.observe(canvas);
  return ()=>observer.disconnect();
}
