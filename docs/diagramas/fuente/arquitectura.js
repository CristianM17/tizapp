// Datos y armado del diagrama de arquitectura de Tizapp.
// Refleja infra/cloudformation.yml: dos funciones Lambda con la misma imagen (una detrás de una Function URL
// y otra disparada por SQS), cola de fallos, reloj de EventBridge, RDS PostgreSQL, S3 privado, Transcribe,
// Secrets Manager, ECR y CloudWatch Logs. Si cambia la plantilla, se cambia aquí y se vuelve a generar el PNG.
(function () {
  const icono = (nombre) => `iconos/${nombre}`;

  // Marca: una pizarra con un botón de jugar.
  const MARCA = `<svg viewBox="0 0 64 64" fill="none"><rect x="7" y="11" width="50" height="36" rx="5" stroke="#FFFFFF" stroke-width="3"/>
    <path d="M27 21.5v15l13-7.5z" fill="#8FE3C4"/><path d="M20 55h24" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/></svg>`;

  // Grupos: clase, izquierda, arriba, ancho, alto, ícono del rótulo, texto, rótulo a la derecha
  const GRUPOS = [
    ["nube", 260, 250, 1240, 738, "AWS-Cloud_32.svg", "AWS Cloud", false],
    ["region", 284, 290, 1194, 682, "Region_32.svg", "Región us-east-1", true],
    ["vpc", 715, 716, 370, 208, "Virtual-private-cloud-VPC_32.svg", "VPC por defecto", false],
    ["subred", 733, 754, 334, 160, "Public-subnet_32.svg", "Subred pública", false],
    ["externo", 1540, 250, 350, 452, "", "Servicios externos", false],
  ];

  // Nodos: id, x, y (centro del ícono), ícono, título, detalle, clases
  const NODOS = [
    // Quienes lo usan
    ["profesor", 1830, 137, "Res_Mobile-client_48_Light.svg", "Profesor", "voz, texto o foto", "recurso estrecho"],
    ["ninos", 140, 548, "Res_Users_48_Light.svg", "Niños", "celular o pantalla del salón, sin cuenta", "recurso estrecho"],
    ["panel", 140, 722, "Res_Client_48_Light.svg", "Panel de Deska", "Tablero del profe, solo lectura", "recurso estrecho"],

    // Entrada y cómputo
    ["url", 425, 565, "Res_Internet_48_Light.svg", "Function URL", "HTTPS público, sin dominio propio", "recurso estrecho"],
    ["web", 640, 565, "Arch_AWS-Lambda_64.svg", "Lambda · tizapp-web", "FastAPI: juego, API de sesión y webhook. Responde y encola", "grande ancho"],
    ["cola", 900, 565, "Arch_Amazon-Simple-Queue-Service_64.svg", "SQS · tizapp-trabajos", "un mensaje por trabajo", "estrecho"],
    ["agentes", 1170, 565, "Arch_AWS-Lambda_64.svg", "Lambda · tizapp-agentes", "agentes, Playwright, Excel y PDF. Hasta 15 minutos", "grande ancho"],
    ["reloj", 765, 455, "Arch_Amazon-EventBridge_64.svg", "EventBridge", "cada minuto", "minimo"],
    ["fallos", 1040, 455, "Arch_Amazon-Simple-Queue-Service_64.svg", "SQS · tizapp-fallos", "cola de fallos", "minimo"],

    // Datos
    ["s3", 900, 338, "Arch_Amazon-Simple-Storage-Service_64.svg", "Amazon S3", "privado: juegos, medios, capturas, hojas y reportes", "ancho"],
    ["rds", 900, 826, "Arch_Amazon-RDS_64.svg", "Amazon RDS · PostgreSQL", "db.t4g.micro, acceso con usuario y clave", "muyancho"],
    ["transcribe", 1345, 392, "Arch_Amazon-Transcribe.png", "Amazon Transcribe", "audio del profesor a texto", "estrecho"],

    // Soporte
    ["iam", 535, 392, "Arch_AWS-Identity-and-Access-Management_64.svg", "IAM", "un rol con lo mínimo", "estrecho"],
    ["secretos", 368, 826, "Arch_AWS-Secrets-Manager_64.svg", "Secrets Manager", "token del bot y claves", "estrecho"],
    ["ecr", 528, 826, "Arch_Amazon-Elastic-Container-Registry_64.svg", "Amazon ECR", "una imagen, dos funciones", "estrecho"],
    ["logs", 1262, 826, "Arch_Amazon-CloudWatch_64.svg", "CloudWatch Logs", "retención de 14 días", "minimo"],
    ["pila", 1404, 826, "Arch_AWS-CloudFormation_64.svg", "CloudFormation", "toda la pila como código", "minimo"],

    // Fuera de AWS
    ["telegram", 1740, 352, "Res_Chat_48_Light.svg", "Telegram Bot API", "el chat del profesor: bitácora, vista previa, QR y Excel", "recurso ancho"],
    ["claude", 1740, 580, "Res_Generic-Application_48_Light.svg", "API de Claude", "Anthropic: el modelo de los siete agentes", "recurso ancho"],
  ];

  // Flechas: trazo SVG, etiqueta, posición de la etiqueta, alineación
  const FLECHAS = [
    ["M1830 214 V352 H1777", "", 0, 0, "middle"],
    ["M1740 318 V225 H425 V532", "webhook", 1090, 217, "middle"],
    ["M170 548 H391", "HTTPS", 215, 540, "middle"],
    ["M170 722 H304 V576 H391", "/api/tablero", 213, 714, "middle"],
    ["M456 565 H590", "", 0, 0, "middle"],
    ["M686 565 H860", "encola el trabajo", 773, 557, "middle"],
    ["M936 565 H1120", "un trabajo a la vez", 1028, 557, "middle"],
    ["M801 455 H886 V525", "revisa cierres", 840, 447, "middle"],
    ["M914 529 V455 H1000", "tras 2 intentos", 953, 447, "middle"],
    ["M626 519 V338 H860", "sirve juegos y hojas", 743, 330, "middle"],
    ["M1156 519 V338 H940", "guarda todo lo que genera", 1048, 330, "middle"],
    ["M1196 519 V392 H1305", "voz a texto", 1250, 384, "middle"],
    ["M640 676 V826 H860", "SQL 5432", 678, 818, "middle"],
    ["M1170 676 V826 H940", "SQL 5432", 1132, 818, "middle"],
    ["M1216 548 H1520 V366 H1705", "bitácora, QR y Excel", 1612, 358, "middle"],
    ["M1216 580 H1705", "cada agente consulta al modelo", 1380, 572, "middle"],
  ];

  const NOTAS = [
    "Una sola imagen de contenedor, desplegada como dos funciones.",
    "Las dos funciones corren fuera de la VPC y salen directo a internet.",
    "S3 no es público: el juego y los archivos salen por la API.",
    "El navegador nunca recibe las respuestas: corrige el servidor.",
    "Sin App Runner, CloudFront ni Bedrock: la cuenta no los tiene.",
  ];

  const INSIGNIAS = ["HTTPS", "Secretos fuera del código", "El servidor corrige", "Sin cuentas para el alumno", "IAM mínimo", "Repo sin claves"];

  function armar() {
    const grupos = GRUPOS.map(([clase, x, y, ancho, alto, ico, texto, derecha]) =>
      `<div class="grupo ${clase}" style="left:${x}px;top:${y}px;width:${ancho}px;height:${alto}px">` +
      `<div class="rotulo${derecha ? " derecha" : ""}">${ico ? `<img src="${icono(ico)}" alt="">` : ""}${texto}</div></div>`).join("");

    const flechas = FLECHAS.map(([trazo, texto, x, y, alineacion]) =>
      `<path class="trazo" d="${trazo}" marker-end="url(#punta)"/>` +
      (texto ? `<text x="${x}" y="${y}" text-anchor="${alineacion}">${texto}</text>` : "")).join("");

    const nodos = NODOS.map(([id, x, y, ico, titulo, detalle, clases]) => {
      const mitad = clases.includes("grande") ? 42 : clases.includes("recurso") ? 27 : 32;
      return `<div class="nodo ${clases}" data-id="${id}" style="left:${x}px;top:${y - mitad}px">` +
        `<img src="${icono(ico)}" alt=""><b>${titulo}</b><small>${detalle}</small></div>`;
    }).join("");

    return `<div class="lienzo">
      <div class="barra"><h1>Arquitectura de <b>Tizapp</b> en AWS</h1>
        <div class="marca">${MARCA}Tizapp<small>· el juego de tu clase · equipo JFB DEVS</small></div></div>
      ${grupos}
      <svg class="flechas" viewBox="0 0 1920 1080"><defs>
        <marker id="punta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0 0 10 5 0 10z" fill="#545B64"/></marker></defs>${flechas}</svg>
      ${nodos}
      <div class="notas" style="left:1540px;top:722px;width:350px">
        <h2>Para leerlo</h2><ul>${NOTAS.map((n) => `<li>${n}</li>`).join("")}</ul></div>
      <div class="insignias">${INSIGNIAS.map((i) => `<span class="insignia">${i}</span>`).join("")}</div>
      <div class="pie"><span><b>Tizapp</b> · Deskathon 2026 · infraestructura en <code>infra/cloudformation.yml</code></span>
        <span>github.com/CristianM17/tizapp</span></div>
    </div>`;
  }

  window.Arquitectura = { armar };
})();
