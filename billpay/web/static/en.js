"use strict";
/* English for the Spanish UI, applied to the rendered DOM (app.js keeps its Spanish text).
   Plain script: no modules, no eval, no inline styles, no network.

   Format (parsed by tests/test_en_dictionary.py, keep it one entry per line):
     EN_EXACT    "spanish": "english",          exact text, trimmed, whitespace collapsed
     EN_PATTERNS [/^regex$/flags, "replacement"], anchored; $1..$9 are captured groups,
                 each group is itself looked up (so "Contador" inside a group becomes
                 "Accountant", numbers and IDs pass through unchanged)
     EN_SKIP     "text",                        strings the test should not demand

   Lookup order per text node: exact, exact without a trailing ":", patterns (only those
   whose keyword appears in the text), then each " · "-separated part on its own.
   Server-generated sentences (stories, reasons, findings) are not here: the API returns
   English directly when called with ?lang=en. */

window.EN_EXACT = {
  "Clara · Radar de retención": "Clara · Retention radar",
  "Revisión de retención, conciliación y calidad de datos de BillPay México.": "BillPay Mexico retention, reconciliation and data-quality review.",
  "Saltar al contenido": "Skip to content",
  "CASO DE PRODUCTO": "PRODUCT CASE",
  "MÉXICO": "MEXICO",
  "corte de datos": "data cutoff",
  "Paquete del caso": "Case packet",
  "Cargar datos": "Load data",
  "Restaurar caso": "Restore case",
  "Idioma": "Language",
  "Modo oscuro": "Dark mode",
  "Modo claro": "Light mode",
  "Oscuro": "Dark",
  "Claro": "Light",
  "Tema": "Theme",
  "Español": "Spanish",
  "Inglés": "English",
  "Copiloto": "Copilot",
  "Copiloto de cartera": "Portfolio copilot",
  "COPILOTO DE CARTERA": "PORTFOLIO COPILOT",
  "Pregúntale a los datos": "Ask the data",
  "Cerrar": "Close",
  "Pregunta por qué se van las compañías, a quién llamar esta semana o qué conviene decidir. Si tienes una ficha abierta, el copiloto la usa como contexto.": "Ask why companies leave, who to call this week or what to decide. If a company file is open, the copilot uses it as context.",
  "¿Por qué cae la retención en el mes 5?": "Why does retention drop in month 5?",
  "¿A qué compañías debería llamar CS esta semana?": "Which companies should CS call this week?",
  "¿Retención o piloto de cobranza? Dame los números.": "Retention or collections pilot? Give me the numbers.",
  "Explícame esta compañía": "Explain this company",
  "¿Qué no sabe esta data?": "What doesn't this data know?",
  "Pregunta sobre la cartera…": "Ask about the portfolio…",
  "Pregunta sobre los datos…": "Ask about the data…",
  "Enviar": "Send",
  "Preguntas sugeridas": "Suggested questions",
  "Pensando…": "Thinking…",
  "Las respuestas usan solo las métricas y fichas de esta app. Las 5 columnas del review nunca las decide la IA.": "Answers use only this app's metrics and company files. AI never decides the 5 review columns.",
  "Respuesta generada por IA · verifica los números en su vista": "AI-generated answer · check the numbers in their view",
  "Respuesta determinista (sin IA)": "Deterministic answer (no AI)",
  "Respuesta determinista (sin IA) · desde los datos": "Deterministic answer (no AI) · from the data",
  "verifica los números en su vista": "check the numbers in their view",
  "desde los datos": "from the data",
  "IA activa": "AI on",
  "Sin clave de IA: respuestas deterministas desde los datos": "No AI key: deterministic answers from the data",
  "toda la cartera": "whole portfolio",
  "todo el portafolio": "whole portfolio",
  "Vistas de cartera": "Portfolio views",
  "Panorama": "Overview",
  "Compañías": "Companies",
  "Ficha": "Company file",
  "Prioridad CS": "CS priority",
  "Cobertura": "Coverage",
  "Experimento": "Experiment",
  "Evaluación": "Evaluation",
  "Exportar review": "Export review",
  "Panorama de cartera": "Portfolio overview",
  "PÉRDIDA REAL": "TRUE LAPSE RATE",
  "DE LAS MADURAS": "AMONG MATURE COMPANIES",
  "LECTURA DE CARTERA": "PORTFOLIO READ",
  "El tablero confunde inactividad con abandono.": "The dashboard confuses inactivity with churn.",
  "La pérdida existe, pero es mucho menor que la señal de “sin pago en 30 días”.": "Lapse is real, but far smaller than the “no payment in 30 days” signal.",
  "REGLA DE LECTURA": "READING RULE",
  "Solo contamos como pérdida a quien tenía obligaciones, Clara podía verlas y dejó de pagar por BillPay.": "We only count as lapsed a company that had obligations, that Clara could see, and that stopped paying through BillPay.",
  "Explorar las compañías": "Explore the companies",
  "DE “INACTIVAS” A PÉRDIDA REAL": "FROM “INACTIVE” TO TRUE LAPSE",
  "El tablero marca inactividad.": "The dashboard flags inactivity.",
  "La regla muestra la pérdida real.": "The rule shows true lapse.",
  "Selecciona un segmento para abrir esas compañías.": "Select a segment to open those companies.",
  "DEL DIAGNÓSTICO A LA APUESTA": "FROM DIAGNOSIS TO THE BET",
  "El pago llega.": "The payment arrives.",
  "El detalle, después.": "The detail, later.",
  "Hay una oportunidad de reducir la fricción en conciliación. Si esa mejora retiene compañías, todavía hay que medirlo.": "There is an opportunity to reduce reconciliation friction. Whether that improvement retains companies still has to be measured.",
  "HECHO DEL CASO · ANEXO 5": "CASE FACT · EXHIBIT 5",
  "HOY · PROVEEDOR A": "TODAY · PROVIDER A",
  "DETALLE POR TRANSFERENCIA: +1 DÍA": "PER-TRANSFER DETAIL: +1 DAY",
  "Archivo masivo": "Bulk file",
  "El pago sale sin UUID de factura.": "The payment goes out without the invoice UUID.",
  "Confirmación": "Confirmation",
  "El banco confirma el SPEI; aún falta el detalle individual.": "The bank confirms the SPEI; the per-payment detail is still missing.",
  "Un intento": "One attempt",
  "El matcher no encuentra la factura y no vuelve a intentarlo.": "The matcher can't find the invoice and never retries.",
  "Trabajo manual": "Manual work",
  "El equipo liga pagos al cierre; ~50 min por pago.": "The team links payments at month-end close; ~50 min per payment.",
  "APUESTA A ·": "BET A ·",
  "al llegar el detalle del día siguiente, reintentar el ligado.": "when the next-day detail arrives, retry the link.",
  "No vuelve a mover ni a ejecutar el dinero.": "It never moves or re-executes the money.",
  "CAMBIO PROPUESTO": "PROPOSED CHANGE",
  "DECISIÓN · DOS TRIMESTRES": "DECISION · TWO QUARTERS",
  "A busca mejorar el ligado.": "A aims to improve linking.",
  "F mide si cambia la retención.": "F measures whether retention changes.",
  "de": "of",
  "semanas": "weeks",
  "de ingeniería": "of engineering",
  "Probar A etapa 1 + F": "Test A stage 1 + F",
  "sem.): plantilla UUID y reintento. F (": "wk): UUID template and retry. F (",
  "): inscribir a todas las medianas nuevas en su día 30; la mitad pasa a la plantilla UUID.": "): enroll every new mid company at day 30; half move to the UUID template.",
  "— sem.": "— wk",
  "Leer la señal, no asumir causalidad": "Read the signal; don't assume causality",
  "Comparar retención a 60 días entre tratamiento y control.": "Compare 60-day retention between treatment and control.",
  "Piloto pequeño; no es una prueba concluyente.": "Small pilot; not a conclusive test.",
  "Escalar solo si pasa los límites": "Scale only if it clears the guardrails",
  "Etapa 2: pagos parciales y varias facturas. Sin señal de retención, detener y reasignar esas": "Stage 2: partial payments and multiple invoices. With no retention signal, stop and reassign those",
  "semanas a B.": "weeks to B.",
  "ECONOMÍA DEL CASO BASE": "BASE-CASE ECONOMICS",
  "La elección no se decide por el primer año.": "Year one doesn't decide the choice.",
  "A + F · Retención": "A + F · Retention",
  "C · Cobranza": "C · Collections",
  "Retención": "Retention",
  "Cobranza": "Collections",
  "Caso base: el supuesto de mejora de retención todavía debe probarse.": "Base case: the retention-lift assumption still has to be proven.",
  "Señal primaria: retención a 60 días": "Primary signal: 60-day retention",
  "Guardrail del template UUID: menos de 5% sin ligar": "UUID template guardrail: under 5% unlinked",
  "La decisión final queda en manos del equipo": "The final decision stays with the team",
  "QUIÉN COMPRA Y OPERA": "WHO BUYS AND WHO OPERATES",
  "Pequeña:": "Small:",
  "decide la dueña.": "the owner decides.",
  "Mediana:": "Mid-size:",
  "compra el controller; opera Cuentas por Pagar.": "the controller buys; Accounts Payable operates it.",
  "POR QUÉ BILLPAY": "WHY BILLPAY",
  "El banco mueve dinero en lote, el ERP reconcilia. BillPay combina pago y crédito con bandeja de facturas; conservar al equipo exige que el cierre no añada trabajo.": "The bank moves money in batches; the ERP reconciles. BillPay combines payment and credit with an invoice inbox; keeping the team means month-end close can't add work.",
  "DISEÑO": "DESIGN",
  "EXTERNOS": "EXTERNAL",
  "INGENIERÍA EN RESERVA": "ENGINEERING BUFFER",
  "Fuentes del caso: Anexos 5–7 y memo. La asignación histórica de la app no es un experimento ya ejecutado.": "Case sources: Exhibits 5–7 and the memo. The app's historical assignment is not an experiment that has already run.",
  "RETENCIÓN POR COHORTE": "RETENTION BY COHORT",
  "La caída coincide con el fin de la oferta": "The drop coincides with the end of the offer",
  "VER": "VIEW",
  "Vista de la curva": "Curve view",
  "Con oferta vs. sin oferta": "With vs. without offer",
  "Ventana de 30 vs. 60 días": "30- vs. 60-day window",
  "Definición del tablero": "Dashboard definition",
  "COMPOSICIÓN": "COMPOSITION",
  "Los estados se calculan con las reglas del Anexo 1, con un cambio: ACTIVE exige 2 pagos liquidados desde el 1 de mayo (el Anexo 1 y el memo piden 1). Sin modelo ni predicción.": "States are computed with the Exhibit 1 rules, with one change: ACTIVE needs 2 settled payments since 1 May (Exhibit 1 and the memo ask for 1). No model, no prediction.",
  "Ver las señales, cifras y límites que respaldan la decisión": "See the signals, figures and limits behind the decision",
  "EVIDENCIA DEL PAQUETE": "PACKET EVIDENCE",
  "La fricción aparece": "Friction shows up",
  "antes de la baja.": "before the churn.",
  "Revisión de compañías": "Company review",
  "ANEXO 1": "EXHIBIT 1",
  "Revisión individual": "Company-by-company review",
  "El estado y las cuatro métricas, con la regla que las produjo.": "The state and the four metrics, with the rule that produced them.",
  "Buscar por ID…": "Search by ID…",
  "Buscar compañía": "Search company",
  "Filtrar estado": "Filter by state",
  "Todos los estados": "All states",
  "Filtrar oferta": "Filter by offer",
  "Con y sin oferta": "With and without offer",
  "Sin oferta": "No offer",
  "Filtrar canal": "Filter by channel",
  "Todos los canales": "All channels",
  "Filtrar tamaño": "Filter by size",
  "Todos los tamaños": "All sizes",
  "Mediana · equipo 3+": "Mid-size · team 3+",
  "Chica · equipo 1–2": "Small · team 1–2",
  "Ordenar compañías": "Sort companies",
  "Ordenar por ID": "Sort by ID",
  "Mayor contribución": "Highest contribution",
  "Mayor share BillPay": "Highest BillPay share",
  "Mayor share sin auto-match": "Highest share not auto-matched",
  "← Anterior": "← Previous",
  "Siguiente →": "Next →",
  "Anterior": "Previous",
  "Siguiente": "Next",
  "Ficha de compañía": "Company file",
  "HISTORIA DE CUENTA": "ACCOUNT HISTORY",
  "Una compañía, en contexto.": "One company, in context.",
  "Busca un ID para leer su evolución y revisar sugerencias de conciliación.": "Search an ID to read its history and review reconciliation suggestions.",
  "ID de compañía": "Company ID",
  "Abrir ficha": "Open file",
  "ENTREVISTAS": "INTERVIEWS",
  "Cuando pides una explicación, se envía a OpenAI la pregunta que escribes y métricas agregadas de esta ficha. No se envían nombres ni IDs de compañías, pagos o facturas. La clave permanece en el servidor.": "When you ask for an explanation, your question and aggregate metrics from this file are sent to OpenAI. No company, payment or invoice names or IDs are sent. The key stays on the server.",
  "Prioridad de Customer Success": "Customer Success priority",
  "ORDENADO POR VALOR EN RIESGO": "SORTED BY VALUE AT RISK",
  "Qué cuenta atender primero.": "Which account to handle first.",
  "Compañías medianas activas con señales de fricción en conciliación. La prioridad es una regla operativa, no una probabilidad de abandono.": "Active mid-size companies showing reconciliation friction. Priority is an operating rule, not a churn probability.",
  "Compañías activas de tamaño medio (equipo de finanzas de 3 o más, o 51+ empleados) con señales de fricción en conciliación. La prioridad es contribución × fricción: una regla operativa, no una probabilidad de abandono.": "Active mid-size companies (finance team of 3 or more, or 51+ employees) showing reconciliation friction. Priority is contribution × friction: an operating rule, not a churn probability.",
  "COLA DE TRABAJO": "WORK QUEUE",
  "Antes del próximo cierre": "Before the next month-end close",
  "Descargar CSV": "Download CSV",
  "Calidad y cobertura de datos": "Data quality and coverage",
  "CONFIANZA EN LOS DATOS": "DATA CONFIDENCE",
  "Qué vemos y qué falta.": "What we see and what's missing.",
  "La cobertura condiciona qué estados pueden juzgarse. Las advertencias del cargador quedan visibles para revisión.": "Coverage determines which states can be judged. Loader warnings stay visible for review.",
  "Diseño del experimento de retención": "Retention experiment design",
  "APUESTA A + F": "BET A + F",
  "DISEÑO DE MEDICIÓN": "MEASUREMENT DESIGN",
  "Probar antes de escalar.": "Test before scaling.",
  "Asignación balanceada para onboarding de compañías medianas que empiezan pagando uno por uno.": "Balanced assignment for onboarding mid-size companies that start out paying one by one.",
  "Evaluación del sugeridor": "Suggester evaluation",
  "CONCILIACIÓN": "RECONCILIATION",
  "CONTRA ELECCIONES HUMANAS": "AGAINST HUMAN CHOICES",
  "¿Cuándo ayuda el sugeridor?": "When does the suggester help?",
  "Replay de pagos ligados manualmente, ocultando antes sus propias asignaciones.": "Replay of manually linked payments, with their own assignments hidden first.",
  "CALIDAD POR VENTANA": "QUALITY BY WINDOW",
  "¿Cuánto historial necesita?": "How much history does it need?",
  "Replay con pagos manuales ocultos": "Replay with manual payments hidden",
  "ROBUSTEZ": "ROBUSTNESS",
  "Prueba fuera de muestra": "Out-of-sample test",
  "LÍMITES DEL PAQUETE": "PACKET LIMITS",
  "Qué no prueba este score": "What this score doesn't prove",
  "Ver desglose técnico por proveedor y tipo de sugerencia": "See the technical breakdown by provider and suggestion type",
  "REVISIÓN DE CARTERA": "PORTFOLIO REVIEW",
  "Reglas deterministas": "Deterministic rules",
  "decisiones humanas": "human decisions",
  "trazabilidad visible": "visible traceability",
  "ID compañía": "Company ID",
  "Estado": "State",
  "Share BillPay 3m": "BillPay share 3m",
  "Sin auto-match 3m": "Not auto-matched 3m",
  "Contribución 3m · MXN": "Contribution 3m · MXN",
  "Canal": "Channel",
  "Oferta": "Offer",
  "Tamaño": "Size",
  "Equipo fin.": "Finance team",
  "Fuente": "Source",
  "Completa": "Complete",
  "Parcial": "Partial",
  "Desconectada": "Disconnected",
  "Desde": "From",
  "Hasta": "To",
  "Archivo": "File",
  "Filas": "Rows",
  "Grupo": "Arm",
  "Alta": "High",
  "Media": "Medium",
  "Baja": "Low",
  "Pagos · 30 días": "Payments · 30 days",
  "Share pago individual": "Single-payment share",
  "Contacto CS": "CS contact",
  "Adoptó UUID": "Adopted UUID",
  "Retención 60d": "Retention 60d",
  "Actualizado": "Updated",
  "Pagos": "Payments",
  "Confianza": "Confidence",
  "Propuesta": "Suggestion",
  "Decisión": "Decision",
  "Motivo de decisión": "Decision reason",
  "ID de pago": "Payment ID",
  "Fecha": "Date",
  "Monto": "Amount",
  "Origen": "Origin",
  "Proveedor": "Provider",
  "Proveedor principal": "Main provider",
  "Conciliación": "Reconciliation",
  "Liga actual": "Current link",
  "Tipo": "Type",
  "Motivo": "Reason",
  "Revisó": "Reviewed by",
  "Fecha de revisión": "Review date",
  "Sin ligar · Q1": "Unlinked · Q1",
  "Sin ligar · Q2": "Unlinked · Q2",
  "Pagos sin ligar · Q2": "Unlinked payments · Q2",
  "Minutos manuales / mes": "Manual minutes / month",
  "Pagos / archivo · Q1": "Payments / file · Q1",
  "Pagos / archivo · Q2": "Payments / file · Q2",
  "Sugerencias alta confianza": "High-confidence suggestions",
  "Señales de riesgo": "Risk signals",
  "Siguiente acción": "Next action",
  "Liquidados": "Settled",
  "Rechazados": "Rejected",
  "Liquidado · MXN": "Settled · MXN",
  "Origen de pagos": "Payment origin",
  "Mezcla de proveedor": "Provider mix",
  "Financiado · %": "Financed · %",
  "Sin auto-match · %": "Not auto-matched · %",
  "Obligaciones vencidas": "Obligations due",
  "Pagado por vencimiento · %": "Paid of due · %",
  "Contribución · MXN": "Contribution · MXN",
  "Contactos de soporte": "Support contacts",
  "Minutos de conciliación": "Reconciliation minutes",
  "Mes": "Month",
  "Activa": "Active",
  "Perdida": "Lapsed",
  "Sin vencimientos": "Nothing due",
  "Cobertura insuficiente": "Insufficient coverage",
  "Reciente": "Recent",
  "Advertencias de datos:": "Data warnings:",
  "maduras": "mature",
  "sin pago en 30 días": "no payment in 30 days",
  "pérdida real": "truly lapsed",
  "personas por grupo en el plan histórico disponible; no se ha ejecutado la intervención.": "companies per arm in the available historical plan; the intervention has not been run.",
  "personas por grupo en la asignación actual.": "companies per arm in the current assignment.",
  "Siguen activas": "Still active",
  "Clara no puede verlas": "Clara can't see them",
  "Pérdida (LAPSED)": "Lapse (LAPSED)",
  "sin pago en": "no payment in",
  "No hay puntos suficientes para trazar esta curva.": "Not enough points to draw this curve.",
  "Gráfica": "Chart",
  "Sin oferta · pago en 30 días": "No offer · paid within 30 days",
  "Sin oferta · pago en 60 días": "No offer · paid within 60 days",
  "Dashboard · 30 días": "Dashboard · 30 days",
  "Sin oferta · ventana 60 días": "No offer · 60-day window",
  "FIN0_120 · 30 días": "FIN0_120 · 30 days",
  "Sin oferta · 30 días": "No offer · 30 days",
  "Al contar una ventana de 60 días, se reduce el falso abandono de quienes pagan cada dos meses.": "Counting a 60-day window reduces false churn among companies that pay every two months.",
  "La línea del dashboard promedia cohortes distintas según el periodo completado; es una referencia descriptiva, no una comparación causal.": "The dashboard line averages different cohorts depending on the period completed; it is a descriptive reference, not a causal comparison.",
  "La caída coincide con el fin de la oferta de 120 días. Es una asociación descriptiva; no demuestra por sí sola que la oferta causara el abandono.": "The drop coincides with the end of the 120-day offer. It is a descriptive association; on its own it doesn't prove the offer caused the churn.",
  "Retención por periodo desde el alta": "Retention by period since activation",
  "Fin de oferta": "Offer ends",
  "Registros de cobertura": "Coverage records",
  "periodos reportados por fuente": "periods reported per source",
  "Sin registro de cobertura": "No coverage record",
  "compañías sin filas en data_coverage.csv": "companies with no rows in data_coverage.csv",
  "Advertencias": "Warnings",
  "valores no interpretados o referencias huérfanas": "uninterpreted values or orphan references",
  "FUENTES": "SOURCES",
  "Visibilidad por origen": "Visibility by source",
  "Los conteos son filas de cobertura; una compañía puede aparecer más de una vez por periodo.": "Counts are coverage rows; a company can appear more than once per period.",
  "Sin fecha": "No date",
  "INGESTA": "INGESTION",
  "Tamaño del paquete": "Packet size",
  "REVISAR ANTES DE INTERPRETAR": "REVIEW BEFORE INTERPRETING",
  "Sin advertencias de carga en este conjunto.": "No load warnings in this dataset.",
  "Pendiente": "Pending",
  "Sin registrar": "Not recorded",
  "Sin seguimiento": "No follow-up",
  "Contactada": "Contacted",
  "Sin respuesta": "No response",
  "Sí": "Yes",
  "No": "No",
  "Retenida": "Retained",
  "No retenida": "Not retained",
  "MUESTRA ELEGIBLE": "ELIGIBLE SAMPLE",
  "INTERVENCIÓN": "INTERVENTION",
  "Plantilla UUID a día 30": "UUID template at day 30",
  "CONTROL": "CONTROL",
  "Onboarding habitual": "Standard onboarding",
  "DESBALANCE": "IMBALANCE",
  "participantes": "participants",
  "COHORTE REAL (PROSPECTIVA)": "REAL COHORT (PROSPECTIVE)",
  "POR BRAZO": "PER ARM",
  "compañías": "companies",
  "EFECTO MÍNIMO DETECTABLE": "MINIMUM DETECTABLE EFFECT",
  "Qué implica:": "What it means:",
  "un trimestre no alcanza para medir retención con confianza. La lectura principal es el indicador temprano (pagos que se ligan solos y adopción de la plantilla UUID), y la retención a 60 días se sigue durante dos trimestres.": "one quarter is not enough to measure retention with confidence. The main read is the leading indicator (payments that link on their own and UUID template adoption), and 60-day retention is tracked over two quarters.",
  "PROTOCOLO": "PROTOCOL",
  "Una intervención, un resultado medible.": "One intervention, one measurable outcome.",
  "Tratamiento": "Treatment",
  "Customer Success acompaña a la compañía a migrar a la plantilla de pago masivo con UUID en el día 30.": "Customer Success helps the company migrate to the bulk-payment template with UUID on day 30.",
  "Control": "Control",
  "Continúa con el onboarding habitual. No se retrasa ni se retira ninguna función disponible.": "Continues with standard onboarding. No available feature is delayed or withdrawn.",
  "Resultado primario": "Primary outcome",
  "Retención a 60 días desde la asignación. Reportar también adopción de UUID y conciliación automática.": "60-day retention from assignment. Also report UUID adoption and automatic reconciliation.",
  "Responsable": "Owner",
  "Nombre o iniciales": "Name or initials",
  "Exportar registro CSV": "Export log CSV",
  "Intervención": "Intervention",
  "No hay compañías elegibles en este conjunto.": "No eligible companies in this dataset.",
  "La muestra requiere compañías IMMATURE, equipo financiero de 3+, pagos SINGLE en sus primeros 30 días y actividad en junio de 2026.": "The sample requires IMMATURE companies, a finance team of 3+, SINGLE payments in their first 30 days and activity in June 2026.",
  "Plan de muestra histórica, no resultado causal.": "Historical sample plan, not a causal result.",
  "El paquete termina el 5 de julio de 2026. Usa la asignación como ejemplo de balance; para ejecutar un experimento nuevo, aplique estos criterios a una cohorte prospectiva y defina su fecha de inicio.": "The packet ends on July 5, 2026. Use the assignment as an example of balance; to run a new experiment, apply these criteria to a prospective cohort and set its start date.",
  "SEGUIMIENTO OPERATIVO": "OPERATIONAL TRACKING",
  "Registro de participantes": "Participant log",
  "Se guarda en este navegador": "Saved in this browser",
  "No se pudo guardar en este navegador. Exporte el registro antes de salir.": "Couldn't save in this browser. Export the log before leaving.",
  "No se pudo guardar en este navegador. Exporte la bitácora antes de salir.": "Couldn't save in this browser. Export the audit log before leaving.",
  "Contador": "Accountant",
  "Ventas": "Sales",
  "Autoservicio": "Self-serve",
  "Sin resultados": "No results",
  "No hay actividad mensual para mostrar.": "No monthly activity to show.",
  "Pagos liquidados": "Settled payments",
  "Pagos liquidados por mes": "Settled payments by month",
  "% de pagos sin auto-match": "% of payments not auto-matched",
  "% de pagos sin auto-match por mes": "% of payments not auto-matched by month",
  "Proporción sin auto-match": "Share not auto-matched",
  "Pagos y conciliación por mes": "Payments and reconciliation by month",
  "Leyendo ficha y actividad…": "Reading file and activity…",
  "Uso de BillPay": "BillPay usage",
  "de lo pagado en el trimestre": "of what was paid this quarter",
  "Sin auto-match": "Not auto-matched",
  "de los pagos liquidados": "of settled payments",
  "Contribución": "Contribution",
  "últimos tres meses": "last three months",
  "Último pago": "Last payment",
  "Sin pagos": "No payments",
  "en el paquete": "in the packet",
  "FICHA DE CUENTA": "ACCOUNT FILE",
  "Canal sin dato": "Channel unknown",
  "Industria no reportada": "Industry not reported",
  "s/d": "n/a",
  "ACTIVIDAD": "ACTIVITY",
  "Pagos y conciliación": "Payments and reconciliation",
  "últimos 12 meses": "last 12 months",
  "POR QUÉ TIENE ESTE ESTADO": "WHY IT HAS THIS STATE",
  "Las reglas de estado": "The state rules",
  "Valor actual": "Current value",
  "CONTEXTO": "CONTEXT",
  "Perfil operativo": "Operating profile",
  "COPILOTO DE CUENTA": "ACCOUNT COPILOT",
  "Entender esta historia": "Understand this story",
  "Una explicación breve basada en las reglas, las métricas y la actividad de esta ficha.": "A short explanation based on the rules, metrics and activity in this file.",
  "Pregunta opcional sobre esta cuenta…": "Optional question about this account…",
  "Explicar esta ficha": "Explain this file",
  "Ver el detalle mes a mes y cobertura de datos": "See month-by-month detail and data coverage",
  "Periodos de cobertura": "Coverage periods",
  "Cargando propuestas de conciliación…": "Loading reconciliation suggestions…",
  "Para activar esta función, configura OPENAI_API_KEY en el servidor.": "To enable this feature, set OPENAI_API_KEY on the server.",
  "Preparando explicación…": "Preparing explanation…",
  "La ficha se envía de forma segura desde el servidor. Esto puede tomar unos segundos.": "The file is sent securely from the server. This may take a few seconds.",
  "No se pudo explicar la ficha.": "Couldn't explain this file.",
  "Explicar de nuevo": "Explain again",
  "Todos los pagos liquidados de esta compañía se ligaron automáticamente.": "All of this company's settled payments were linked automatically.",
  "Revisar propuestas de conciliación": "Review reconciliation suggestions",
  "Exportar bitácora CSV": "Export audit log CSV",
  "Las decisiones se guardan en este navegador.": "Decisions are saved in this browser.",
  "Sin ligar": "Unlinked",
  "Ligado a mano": "Linked manually",
  "Ligado solo": "Auto-linked",
  "Monto exacto": "Exact amount",
  "Sin candidata": "No candidate",
  "sin candidata": "no candidate",
  "= cliente": "= customer",
  "difiere": "differs",
  "Seleccionar motivo": "Select reason",
  "Coincidencia confirmada": "Match confirmed",
  "Importe distinto": "Different amount",
  "Factura equivocada": "Wrong invoice",
  "Sin evidencia suficiente": "Not enough evidence",
  "Otro": "Other",
  "Aceptar": "Accept",
  "Rechazar": "Reject",
  "ACEPTADA": "ACCEPTED",
  "RECHAZADA": "REJECTED",
  "Ejecutando replay de conciliaciones…": "Running reconciliation replay…",
  "Pagos en replay": "Payments in replay",
  "links manuales ocultos": "manual links hidden",
  "Precisión top 1": "Top-1 precision",
  "en este paquete": "in this packet",
  "pagos con propuesta": "payments with a suggestion",
  "Confianza alta": "High confidence",
  "de las propuestas": "of suggestions",
  "Precisión y cobertura del sugeridor por ventana de búsqueda": "Suggester precision and coverage by search window",
  "Configuración usada": "Setting used",
  "pagos de ajuste": "tuning payments",
  "pagos fuera de muestra": "out-of-sample payments",
  "La separación es por ID par/impar, no por tiempo. Es útil como comprobación de implementación, pero no sustituye una evaluación en libros con más competencia entre facturas.": "The split is by even/odd ID, not by time. It is useful as an implementation check, but it doesn't replace an evaluation on books with more competition between invoices.",
  "compañías con facturas abiertas repetidas por importe": "companies with open invoices repeated by amount",
  "La prueba sí confirma que la referencia para ligar pagos existe y respalda probar el reintento cuando llega el detalle tardío de Proveedor A.": "The test does confirm that the reference for linking payments exists, and supports testing the retry when Provider A's late detail arrives.",
  "El score perfecto es específico de este paquete: úsalo para verificar la lógica del replay, no como promesa de precisión en producción.": "The perfect score is specific to this packet: use it to verify the replay logic, not as a promise of production precision.",
  "Detalle por tipo de propuesta": "Breakdown by suggestion type",
  "Importe exacto": "Exact amount",
  "Varias facturas": "Multiple invoices",
  "Pago parcial": "Partial payment",
  "Resultado del conjunto": "Dataset result",
  "Tiempo manual potencial en la muestra": "Potential manual time in the sample",
  "Precisión cuando hay propuesta": "Precision when there is a suggestion",
  "Tiempo medio por liga manual": "Average time per manual link",
  "precisión": "precision",
  "Sin datos para mostrar.": "No data to show.",
  "Cargando…": "Loading…",
  "enero": "January",
  "febrero": "February",
  "marzo": "March",
  "abril": "April",
  "mayo": "May",
  "junio": "June",
  "julio": "July",
  "agosto": "August",
  "septiembre": "September",
  "octubre": "October",
  "noviembre": "November",
  "diciembre": "December",
  "ENE": "JAN",
  "ABR": "APR",
  "AGO": "AUG",
  "DIC": "DEC",
  "A + F · LIGAR CADA PAGO Y MEDIR": "A + F · LINK EVERY PAYMENT AND MEASURE",
  "A + F · RETENCIÓN": "A + F · RETENTION",
  "ALERTAS ANTES DEL CIERRE": "ALERTS BEFORE THE CLOSE",
  "AUC CON COMPAÑÍAS NO VISTAS": "AUC ON UNSEEN COMPANIES",
  "Asociación, no causa. No cambia el estado de la regla.": "Association, not cause. It does not change the rule-based state.",
  "Asociación, no causa. Solo usa los primeros 30 días y el perfil de alta; nunca cambia las cinco columnas del review.": "Association, not cause. It only uses the first 30 days and the signup profile; it never changes the five review columns.",
  "C · PILOTO DE COBRANZA": "C · COLLECTIONS PILOT",
  "COMPAÑÍAS DE PRUEBA": "TEST COMPANIES",
  "Cada punto es un grupo de compañías de prueba; su tamaño, cuántas son. Sobre la diagonal, la probabilidad coincide con lo que pasó.": "Each dot is a group of test companies; its size is how many. On the diagonal, the probability matches what happened.",
  "Calculado con sus primeros 30 días y su perfil al darse de alta.": "Computed from its first 30 days and its signup profile.",
  "Calibración del modelo": "Model calibration",
  "Comisiones de cobranza": "Collection fees",
  "Copiar resumen para CS": "Copy summary for CS",
  "Cuando dice 80%, ¿pasa 80%?": "When it says 80%, does 80% happen?",
  "Cuentas en riesgo retenidas": "At-risk accounts kept",
  "ERROR DE PROBABILIDAD (BRIER)": "PROBABILITY ERROR (BRIER)",
  "ESTA SEMANA": "THIS WEEK",
  "Efecto del experimento F": "Effect of experiment F",
  "Entrenando y validando el modelo…": "Training and validating the model…",
  "Fricción en aumento": "Friction rising",
  "Riesgo temprano": "Early risk",
  "Hacia la derecha sube el riesgo, hacia la izquierda lo baja. Flujo de pago comparado contra archivo masivo.": "To the right raises risk, to the left lowers it. Payment workflow compared against bulk file.",
  "LA MISMA MEDIDA PARA LAS DOS OPCIONES": "THE SAME MEASURE FOR BOTH OPTIONS",
  "Las dos caben en las 72 semanas": "Both fit in the 72 weeks",
  "Las dos juntas no caben en las 72 semanas": "Both together do not fit in the 72 weeks",
  "Lo que más sube su riesgo": "What raises its risk most",
  "MODELO ESTADÍSTICO, SIN IA": "STATISTICAL MODEL, NO AI",
  "Margen de crédito que se pierde": "Credit margin lost",
  "Medianas nuevas que se quedan": "New mid-size companies kept",
  "Mismo modelo que el memo. Con los supuestos del memo da A + F −882,166 / +322,854 y C −872,401 / −1,284,002 (un test lo verifica).": "Same model as the memo. With the memo's assumptions it gives A + F −882,166 / +322,854 and C −872,401 / −1,284,002 (a test checks it).",
  "Mueve los supuestos del modelo del memo y mira cómo cambian retención (A + F) y el piloto de cobranza (C). Medida: contribución incremental menos costo de ingeniería y presupuesto externo.": "Move the assumptions of the memo's model and see how retention (A + F) and the collections pilot (C) change. Measure: incremental contribution minus engineering cost and external budget.",
  "Ningún factor lo empuja por encima del promedio.": "No factor pushes it above the average.",
  "No se paga en 36 meses": "Does not pay back within 36 months",
  "No se pudo copiar; usa «Ver el resumen de texto».": "Could not copy; use “Show the text summary”.",
  "Pesos, de mayor a menor": "Weights, largest first",
  "QUÉ MIRA EL MODELO": "WHAT THE MODEL LOOKS AT",
  "Quién se puede ir, y qué hacer antes del cierre.": "Who may leave, and what to do before the close.",
  "Resumen copiado. Pégalo donde trabaja CS.": "Summary copied. Paste it where CS works.",
  "Riesgo de dejar BillPay": "Risk of leaving BillPay",
  "Riesgo y alertas": "Risk and alerts",
  "Simulador de decisión": "Decision simulator",
  "Sin puntaje: tiene menos de 30 días de historia.": "No score: it has under 30 days of history.",
  "Una regresión logística entrenada con los primeros 30 días de cada compañía. Se valida con compañías que no vio. Indica dónde mirar primero; no prueba la causa y nunca cambia las 5 columnas.": "A logistic regression trained on each company's first 30 days. It is validated on companies it never saw. It says where to look first; it does not prove cause and never changes the 5 columns.",
  "Ver el resumen de texto": "Show the text summary",
  "Volver a los supuestos del memo": "Back to the memo's assumptions",
  "¿Y si los supuestos fallan?": "What if the assumptions are wrong?",
  "ALERTA TEMPRANA": "EARLY WARNING",
  "Todas": "All",
  "Alto": "High",
  "Medio": "Medium",
  "Bajo": "Low",
  "Probabilidad predicha": "Predicted probability",
  "LECTURA": "READING",
  "12 meses": "12 months",
  "24 meses": "24 months",
  "DECISIÓN": "DECISION",
  "En juego al mes (MXN)": "At stake per month (MXN)",
  "Por qué": "Why",
  "Acción": "Action",
  "Riesgo": "Risk",
  "No se pudo cargar esta vista.": "This view could not load.",
  "Reintentar": "Retry",
  "% de pagos que no se ligaron solos": "% of payments that did not link by themselves",
  "A QUIÉN AVISAR PRIMERO": "WHO TO TELL FIRST",
  "Buscando en los ocho archivos…": "Searching the eight files…",
  "CAMBIO EN VIVO": "LIVE CHANGE",
  "Cada condición del memo, medida con la data: el valor de hoy, el umbral y lo que se hace si se cruza.": "Each condition in the memo, measured on the data: today's value, the threshold and what we do if it is crossed.",
  "Cambiar de rumbo": "Change course",
  "Con el cambio": "With the change",
  "Con la data del caso, este corte no mueve a ninguna compañía.": "On the case data, this cut moves no company.",
  "Corriendo el review dos veces…": "Running the review twice…",
  "Cuándo se paga cada opción": "When each option pays back",
  "DATA QUE NO HABÍA VISTO": "DATA IT HAD NOT SEEN",
  "Desde el mes 12, cada opción avanza a su ritmo del mes 12. El primer año es un total, no mes a mes.": "From month 12, each option moves at its month-12 run rate. The first year is one total, not month by month.",
  "EL CAMBIO, EN UNA LÍNEA": "THE CHANGE, IN ONE LINE",
  "Ejemplo de id nuevo": "Example of a new id",
  "El semáforo de la apuesta.": "The bet's traffic light.",
  "Ensayar antes de que lo pidan.": "Rehearse before they ask.",
  "Ensayo de la sesión": "Session rehearsal",
  "Ensayo": "Rehearsal",
  "Semáforo": "Traffic light",
  "Incidente": "Incident",
  "Escribe un pago, un archivo masivo, un proveedor, una compañía o un proveedor y día. Todo sale de los ocho archivos; nada se genera.": "Type a payment, a bulk file, a supplier, a company or a provider and day. Everything comes from the eight files; nothing is generated.",
  "Explorar este paquete en la app": "Explore this packet in the app",
  "Generando el paquete y corriendo el review…": "Building the packet and running the review…",
  "Generar y revisar": "Build and check",
  "Grupo de compañías de prueba": "Group of test companies",
  "Incidente de pagos": "Payment incident",
  "Ligado al crearse": "Linked at creation",
  "Ligado por el conciliador": "Linked by the matcher",
  "Ligados a mano": "Linked by hand",
  "Ligados solos": "Linked by themselves",
  "LÍNEA DE TIEMPO": "TIMELINE",
  "Línea base": "Baseline",
  "Mes desde julio 2026": "Month from July 2026",
  "Meses completos, enero a junio de 2026. “Línea base” es el problema medido antes de A: es lo que la apuesta tiene que mover.": "Complete months, January to June 2026. “Baseline” is the problem measured before A: it is what the bet has to move.",
  "Midiendo las condiciones del memo…": "Measuring the memo's conditions…",
  "Mover un corte": "Move a cut",
  "Mover un corte de": "Move a cut of",
  "y ver quién cambia de estado, y correr la app sobre un paquete que nunca vio.": "and see who changes state, and run the app on a packet it never saw.",
  "Ningún test nombra este corte: escribir uno antes del cambio.": "No test names this cut: write one before the change.",
  "No toca el archivo: compara el review con el corte vigente y con el nuevo.": "It does not touch the file: it compares the review with the current cut and with the new one.",
  "Nunca se ligaron": "Never linked",
  "Nunca se ligó": "Never linked",
  "Paquete nuevo en un clic": "A new packet in one click",
  "Por qué ahora": "Why now",
  "QUÉ HACER, EN ORDEN": "WHAT TO DO, IN ORDER",
  "QUÉ NOS HARÍA CAMBIAR DE RUMBO": "WHAT WOULD CHANGE COURSE",
  "QUÉ PASÓ CON CADA PAGO": "WHAT HAPPENED TO EACH PAYMENT",
  "Qué buscar": "What to look up",
  "SESIÓN EN VIVO": "LIVE SESSION",
  "SIN IA": "NO AI",
  "Se fueron de verdad": "Actually left",
  "Se sostiene": "Holds",
  "Semáforo de la apuesta": "The bet's traffic light",
  "Si se cruza:": "If crossed:",
  "Sin eventos puntuales: mira la lista de pagos.": "No single events: see the list of payments.",
  "TESTS QUE LO CUBREN": "TESTS THAT COVER IT",
  "Toma 60% de las compañías, les cambia todos los ids, revuelve filas y columnas, agrega una columna desconocida y escribe con BOM y fin de línea de Windows. Cada compañía debe salir con las mismas cinco columnas.": "Takes 60% of the companies, renames every id, shuffles rows and columns, adds an unknown column and writes with a BOM and Windows line endings. Every company must come out with the same five columns.",
  "Un incidente de pagos, en un minuto.": "A payment incident, in one minute.",
  "Ventana en días:": "Window in days:",
  "compañía cambia": "company changes",
  "compañías cambian": "companies change",
  "el dinero no salió o regresó": "the money did not leave or came back",
  "se paga · mes {m}": "pays back · month {m}",
  "sin pagos": "no payments",
  "Antes": "Before",
  "Después": "After",
  "Estatus": "Status",
  "Monto · MXN": "Amount · MXN",
  "Vigilar": "Watch",
  "Revisar": "Check",
  "Semilla": "Seed",
  "Corte": "Cut",
  "Valor nuevo": "New value",
  "Comparar": "Compare",
  "Idénticas": "Identical",
  "Diferencias": "Differences",
  "C · cobranza": "C · collections",
  "A + F": "A + F",
  "RESULTADO ACUMULADO": "CUMULATIVE RESULT",
  "BillPay México": "BillPay Mexico",
  "Radar de retención": "Retention radar",
  "Caso de estudio": "Case study",
  "Caso de estudio para el proceso de Lead PM. No es un producto oficial de Clara.": "Case study for the Lead PM process. Not an official Clara product.",
  "Caso de estudio para el proceso de Lead PM de BillPay México. No es un producto oficial de Clara. Datos del paquete del caso; corre sin conexión.": "Case study for the BillPay Mexico Lead PM process. Not an official Clara product. Data from the case package; runs offline.",
  "PANORAMA": "OVERVIEW",
  "CORTE 05 JUL 2026": "CUT-OFF 05 JUL 2026",
  "BillPay no pierde clientes por precio.": "BillPay is not losing customers to price.",
  "Los pierde en el cierre de mes.": "It loses them at month-end close.",
  "Solo es pérdida quien tenía algo que pagar, Clara podía verlo y no hizo 2 pagos con BillPay desde el 1 de mayo. Las que pagaron una sola vez no se han ido: el Panorama las separa.": "It only counts as a loss if the company had something due, Clara could see it, and it made fewer than 2 BillPay payments since 1 May. Those that paid once have not left: the Panorama shows them apart.",
  "Ver las compañías perdidas": "See the lost companies",
  "Segmento": "Segment",
  "carrusel": "carousel",
  "Hallazgos": "Findings",
  "Ver la evidencia": "See the evidence",
  "Hallazgo anterior": "Previous finding",
  "Siguiente hallazgo": "Next finding",
  "Pausar": "Pause",
  "Reproducir": "Play",
  "Recorrer hallazgos": "Scrub through findings",
  "Falsas alarmas del tablero": "Dashboard false alarms",
  "Pagos que no se ligan solos": "Payments that don't link on their own",
  "Horas ligando a mano": "Hours linking by hand",
  "Contribución 3 meses": "3-month contribution",
  "al mes · promedio abr–jun": "a month · Apr–Jun average",
  "Este servidor corre una versión anterior de la app. Detenlo y vuelve a iniciarlo con python3 -m billpay serve.": "This server runs an older version of the app. Stop it and start it again with python3 -m billpay serve.",
  "Calculando los hallazgos con la data del caso…": "Computing the findings from the case data…",
  "Cargando": "Loading",
  "sesión expirada": "session expired",
  "Salir": "Sign out",
  "Cerrar sesión": "Sign out",
  "CALIBRACIÓN": "CALIBRATION",
  "OPERACIÓN": "OPERATIONS",
};

window.EN_PATTERNS = [
  [/^Las ([\d,]+) compañías$/, "All $1 companies"],
  [/^([\d,]+) COMPAÑÍAS$/, "$1 COMPANIES"],
  [/^([\d,]+) compañías$/, "$1 companies"],
  [/^(.+): ([\d,]+) compañías$/, "$1: $2 companies"],
  [/^([\d,]+) de ([\d,]+) compañías$/, "$1 of $2 companies"],
  [/^([\d,]+) de ([\d,]+) compañías maduras dejaron de pagar por BillPay\.$/, "$1 of $2 mature companies stopped paying through BillPay."],
  [/^El tablero marcaba ([\d,]+) como inactivas\. La regla del caso recupera a quienes siguen activas, no tenían vencimientos o perdieron cobertura\.$/, "The dashboard flagged $1 as inactive. The case rule recovers those still active, with nothing due, or that lost coverage."],
  [/^([\d,]+) parecen perdidas\.$/, "$1 look lapsed."],
  [/^Solo ([\d,]+) lo están\.$/, "Only $1 are."],
  [/^([\d,.–—\- \/]+) sem\.$/, "$1 wk"],
  [/^SEM\. (\d+)$/, "WK $1"],
  [/^(\d+) MESES$/, "$1 MONTHS"],
  [/^CORTE (.+)$/, "CUTOFF $1"],
  [/^(\d{1,2}) (ENE|ABR|AGO|DIC) (\d{4})$/, "$1 $2 $3"],
  [/^(\d{1,2}) de (enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre) de (\d{4})$/, "$2 $1, $3"],
  [/^(\d+) días$/, "$1 days"],
  [/^1 día antes del corte$/, "1 day before cutoff"],
  [/^(\d+) días? antes del corte$/, "$1 days before cutoff"],
  [/^([\d,]+) compañías sin pagos recientes, separadas por estado$/, "$1 companies with no recent payments, split by state"],
  [/^Periodo (.+)$/, "Period $1"],
  [/^(.+): (\d+) valor\(es\) vacío\(s\)$/, "$1: $2 empty value(s)"],
  [/^Estado de cobertura no reconocido: (.+)$/, "Unrecognized coverage status: $1"],
  [/^Advertencias de datos: (.+)$/, "Data warnings: $1"],
  [/^([\d,]+) compañías · página ([\d,]+) de ([\d,]+)$/, "$1 companies · page $2 of $3"],
  [/^Página ([\d,]+) de ([\d,]+)$/, "Page $1 of $2"],
  [/^([\d,]+)–([\d,]+) de ([\d,]+)$/, "$1–$2 of $3"],
  [/^([\d,]+) de ([\d,]+)$/, "$1 of $2"],
  [/^(.+): ([\d,]+) pagos$/, "$1: $2 payments"],
  [/^(.+): ([\d,]+) pagos liquidados$/, "$1: $2 settled payments"],
  [/^(.+): (\d+)% de ([\d,]+) pagos sin auto-match$/, "$1: $2% of $3 payments not auto-matched"],
  [/^([\d,]+) pagos$/, "$1 payments"],
  [/^ENTREVISTA (\S+)$/, "INTERVIEW $1"],
  [/^equipo financiero (.+)$/, "finance team $1"],
  [/^Motor: (.+?)\. Solo se envían datos de esta ficha cuando lo solicitas\.$/, "Engine: $1. Data from this file is sent only when you ask."],
  [/^Explicación generada con (.+?)\. Verifica cifras y decisiones en las reglas deterministas\.$/, "Explanation generated with $1. Check figures and decisions against the deterministic rules."],
  [/^([\d,–]+) pagos sin ligar; ([\d,–]+) con confianza alta\. La sugerencia orienta la revisión, no modifica pagos\.$/, "$1 unlinked payments; $2 with high confidence. The suggestion guides the review; it doesn't change payments."],
  [/^([\d.,]+%|–) precisión$/, "$1 precision"],
  [/^En este paquete, los ([\d,]+) pagos del replay tenían un solo candidato\. Por eso el 100% no demuestra que el ranking resuelva ambigüedades\.$/, "In this packet, the $1 replay payments each had a single candidate. So 100% doesn't show that the ranking resolves ambiguity."],
  [/^Cargando y revisando (.+)…$/, "Loading and checking $1…"],
  [/^Listo: (.+), ([\d,]+) compañías\. Los datos cargados viven solo en memoria\.$/, "Done: $1, $2 companies. Uploaded data lives in memory only."],
  [/^No se pudo cargar el ZIP: (.+)$/, "Couldn't load the ZIP: $1"],
  [/^No pude responder: (.+)$/, "Couldn't answer: $1"],
  [/^medianas nuevas por trimestre \((\d+),(\d+) al mes, (\S+) a (\S+)\)$/, "new mid-size companies per quarter ($1.$2 a month, $3 to $4)"],
  [/^medianas nuevas por trimestre \(([\d.,]+) al mes, (\S+) a (\S+)\)$/, "new mid-size companies per quarter ($1 a month, $2 to $3)"],
  [/^en retención a 60 días, sobre una base de pérdida de ([\d.,]+%?|–) \(80% de potencia, 5%\)$/, "in 60-day retention, on a lapse baseline of $1 (80% power, 5%)"],
  [/^(?:el )?contexto: (.+)$/, "context: $1"],
  [/^Generado por IA \((.*)\) con los datos de la app$/, "AI-generated ($1) from the app's data"],
  [/^Explícame (\S+)$/, "Explain $1"],
  [/^Datos: (.+)$/, "Data: $1"],
  [/^Alertas antes del cierre del (.+)$/, "Alerts before the $1 close"],
  [/^Hacer antes del (.+?)\. Orden: dinero en juego al mes \(probabilidad × contribución\)\.$/, "Act by $1. Order: money at stake per month (probability × contribution)."],
  [/^Se paga en el mes (\d+) \(desde jul 2026\)$/, "Pays back in month $1 (from Jul 2026)"],
  [/^entrenado con ([\d,]+); separación fija por id$/, "trained on $1; fixed split by id"],
  [/^vs ([\d.]+) si se predice la tasa promedio$/, "vs $1 predicting the average rate"],
  [/^vs ([\d.]+) usando solo el segmento$/, "vs $1 using the segment only"],
  [/^(.+) al mes en juego$/, "$1 a month at stake"],
  [/^(.+) gana en los dos horizontes\.$/, "$1 wins on both horizons."],
  [/^(.+) pierde menos en 12 meses; (.+) gana a 24 meses\.$/, "$1 loses less over 12 months; $2 wins at 24 months."],
  [/^(.+) pierde menos en los dos horizontes; ninguna se paga a 24 meses\.$/, "$1 loses less on both horizons; neither pays back within 24 months."],
  [/^(.+?) gana en 12 meses; (.+?) gana a 24 meses\.$/, "$1 wins over 12 months; $2 wins at 24 months."],
  [/^(.+?) gana en 12 meses; (.+?) pierde menos a 24 meses\.$/, "$1 wins over 12 months; $2 loses less at 24 months."],
  [/^(.+?) pierde menos en 12 meses; (.+?) gana a 24 meses\.$/, "$1 loses less over 12 months; $2 wins at 24 months."],
  [/^(.+?) pierde menos en 12 meses; (.+?) pierde menos a 24 meses\.$/, "$1 loses less over 12 months; $2 loses less at 24 months."],
  [/^(.+) gana en 12 meses$/, "$1 wins over 12 months"],
  [/^(.+) pierde menos en 12 meses$/, "$1 loses less over 12 months"],
  [/^(.+) gana a 24 meses\.$/, "$1 wins at 24 months."],
  [/^(.+) pierde menos a 24 meses\.$/, "$1 loses less at 24 months."],
  [/^costo (MXN [\d,]+)$/, "cost $1"],
  [/^(\d+) semanas de ingeniería$/, "$1 engineering weeks"],
  [/^mes (\d+)$/, "month $1"],
  [/^(\d+) sem\.$/, "$1 wk"],
  [/^memo: (.+)$/, "memo: $1"],
  [/^Ver los ([\d,]+) pagos(.*)$/, "See the $1 payments$2"],
  [/^\(y ([\d,]+) más\)$/, "(and $1 more)"],
  [/^ \(y ([\d,]+) más\)$/, " (and $1 more)"],
  [/^Las cinco columnas coinciden en las ([\d,]+) compañías del paquete nuevo\.$/, "The five columns match for all $1 companies of the new packet."],
  [/^Paquete sintético · semilla (\d+)$/, "Synthetic packet · seed $1"],
  [/^Quiénes y por qué \(([\d,]+) de ([\d,]+)\)$/, "Who and why ($1 of $2)"],
  [/^umbral ([\d.,%]+) al mes$/, "threshold $1 a month"],
  [/^umbral ([\d.,%]+)$/, "threshold $1"],
  [/^([\d.,]+) al mes$/, "$1 a month"],
  [/^(.+) de estado$/, "$1 state"],
  [/^([\d,]+) diferencias: revisar antes de entregar\.$/, "$1 differences: check before delivering."],
  [/^([\d,]+) ligados a mano$/, "$1 linked by hand"],
  [/^([\d,]+) pagos liquidados$/, "$1 settled payments"],
  [/^(.+) rechazado o sin ligar$/, "$1 rejected or unlinked"],
  [/^([\d.]+)% de ([\d,]+) pagos$/, "$1% of $2 payments"],
  [/^(.+): cambia en ([\d,]+) compañías$/, "$1: changes for $2 companies"],
  [/^Primera lectura:$/, "First readout:"],
  [/^Valor actual: (.+)$/, "Current value: $1"],
  [/^Las dos caben en las 72 semanas \(A \+ F (\d+), ambas (\d+)\)\.$/, "Both fit in the 72 weeks (A + F $1, both $2)."],
  [/^Las dos juntas no caben en las 72 semanas \(A \+ F (\d+), ambas (\d+)\)\.$/, "Both together do not fit in the 72 weeks (A + F $1, both $2)."],
  [/^(\d[\d,]*) de (\d[\d,]*) maduras$/, "$1 of $2 matured"],
  [/^de (\d[\d,]*) “inactivas” a 30 días$/, "of $1 “inactive” at 30 days"],
  [/^(\d[\d,]*) pagos · abr–jun$/, "$1 payments · Apr–Jun"],
  [/^(\d[\d,]*) compañías$/, "$1 companies"],
  [/^En vivo · (.+)$/, "Live · $1"],
];

/* Not demanded by the test: "en-US" and "lang=en" are a locale tag and a query string, not UI
   text. "{…} {…} antes del corte" is built from a nested template ("1 día" / "12 días"), which
   the extractor cannot rebuild; the two "antes del corte" patterns above cover it. */
window.EN_SKIP = [
  "en-US",
  "lang=en",
  "{…} {…} antes del corte",
  "[data-o=\"{…}\"]",
  "alertas_cierre.csv",
];

(function () {
  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, CODE: 1, NOSCRIPT: 1, TEMPLATE: 1 };
  var ATTR_ONLY_TAGS = { TEXTAREA: 1 };  // translate placeholder/title, never the typed text
  var ATTRS = ["placeholder", "title", "aria-label"];
  var SKIP_SELECTOR = "script,style,code,noscript,textarea,[data-no-i18n],.id,.mono";
  var HAS_LETTER = /[A-Za-zÀ-ÿ]/;
  var ID_LIKE = /^[A-Z]{2,6}[-_][A-Z0-9_-]+$/;
  var CACHE_LIMIT = 50000;

  var EXACT = new Map();
  Object.keys(window.EN_EXACT).forEach(function (k) {
    EXACT.set(k.replace(/\s+/g, " ").trim(), window.EN_EXACT[k]);
  });

  /* Quick keyword per pattern: the longest literal letter run that every match must contain. */
  function patternKey(source, flags) {
    var s = source.replace(/\\./g, " ").replace(/\[[^\]]*\]/g, " ")
      .replace(/\([^()]*\|[^()]*\)/g, " ").replace(/\([^()]*\)[?*]/g, " ")
      .replace(/[A-Za-zÀ-ÿ][?*{]/g, " ");
    var runs = s.match(/[A-Za-zÀ-ÿ]{3,}/g);
    if (!runs) return null;
    var key = runs.reduce(function (a, b) { return b.length > a.length ? b : a; });
    return flags.indexOf("i") >= 0 ? key.toLowerCase() : key;
  }
  var PATTERNS = window.EN_PATTERNS.map(function (p) {
    var flags = p[0].flags.replace("g", "").replace("y", "");
    return { re: new RegExp(p[0].source, flags), rep: p[1], key: patternKey(p[0].source, flags), ci: flags.indexOf("i") >= 0 };
  });

  var cache = new Map();

  function core(text, depth) {
    var hit = EXACT.get(text);
    if (hit !== undefined) return hit;
    if (!HAS_LETTER.test(text) || ID_LIKE.test(text)) return null;
    var memo = cache.get(text);
    if (memo !== undefined) return memo;
    var out = null;
    if (text.charAt(text.length - 1) === ":" && depth < 3) {
      var head = core(text.slice(0, -1).trim(), depth + 1);
      if (head != null) out = head + ":";
    }
    if (out == null) {
      var lower = null;
      for (var i = 0; i < PATTERNS.length; i++) {
        var p = PATTERNS[i];
        if (p.key) {
          var hay = p.ci ? (lower || (lower = text.toLowerCase())) : text;
          if (hay.indexOf(p.key) < 0) continue;
        }
        var m = p.re.exec(text);
        if (!m) continue;
        out = p.rep.replace(/\$(\d)/g, function (_, k) {
          var g = m[+k];
          if (g == null) return "";
          var t = depth < 2 ? core(g, depth + 1) : null;
          return t != null ? t : g;
        });
        break;
      }
    }
    if (out == null && depth < 2 && text.indexOf(" · ") >= 0) {
      var parts = text.split(" · "), changed = false;
      for (var j = 0; j < parts.length; j++) {
        var t = core(parts[j], depth + 1);
        if (t != null && t !== parts[j]) { parts[j] = t; changed = true; }
      }
      if (changed) out = parts.join(" · ");
    }
    if (cache.size > CACHE_LIMIT) cache.clear();
    cache.set(text, out);
    return out;
  }

  /* Spanish string -> English string (whitespace around it kept), or null if unknown. */
  function translateString(s) {
    if (!s) return null;
    var trimmed = s.trim();
    if (!trimmed) return null;
    var lead = s.slice(0, s.indexOf(trimmed.charAt(0)));
    var trail = s.slice(lead.length + trimmed.length);
    var key = /\s\s|[\t\n\r]/.test(trimmed) ? trimmed.replace(/\s+/g, " ") : trimmed;
    var en = core(key, 0);
    return en == null || en === key ? null : lead + en + trail;
  }

  var TEXT_ORIG = new WeakMap();   // Text node -> { es, en }
  var ATTR_ORIG = new WeakMap();   // Element -> { attr: { es, en } }
  var OPTION_VALUE_ADDED = new WeakMap();

  function translateText(node) {
    var cur = node.nodeValue;
    var rec = TEXT_ORIG.get(node);
    if (rec && cur === rec.en) return;
    var en = translateString(cur);
    if (en == null) { if (rec) TEXT_ORIG.delete(node); return; }
    var parent = node.parentNode;
    // <option> without value: its value is its text. Pin the Spanish value before changing the
    // text so app.js keeps reading and comparing the Spanish values it wrote.
    if (parent && parent.nodeName === "OPTION" && !parent.hasAttribute("value")) {
      parent.setAttribute("value", parent.textContent);
      OPTION_VALUE_ADDED.set(parent, true);
    }
    TEXT_ORIG.set(node, { es: cur, en: en });
    node.nodeValue = en;
  }
  function restoreText(node) {
    var rec = TEXT_ORIG.get(node);
    if (!rec) return;
    if (node.nodeValue === rec.en) node.nodeValue = rec.es;
    TEXT_ORIG.delete(node);
    var parent = node.parentNode;
    if (parent && OPTION_VALUE_ADDED.get(parent)) {
      if (parent.getAttribute("value") === parent.textContent) parent.removeAttribute("value");
      OPTION_VALUE_ADDED.delete(parent);
    }
  }
  function translateAttrs(el, only) {
    if (!el.hasAttributes || !el.hasAttributes()) return;
    var recs = ATTR_ORIG.get(el);
    for (var i = 0; i < ATTRS.length; i++) {
      var name = ATTRS[i];
      if (only && only !== name) continue;
      var cur = el.getAttribute(name);
      if (cur == null || cur === "") continue;
      if (recs && recs[name] && recs[name].en === cur) continue;
      var en = translateString(cur);
      if (en == null) continue;
      if (!recs) { recs = {}; ATTR_ORIG.set(el, recs); }
      recs[name] = { es: cur, en: en };
      el.setAttribute(name, en);
    }
  }
  function restoreAttrs(el) {
    var recs = ATTR_ORIG.get(el);
    if (!recs) return;
    Object.keys(recs).forEach(function (name) {
      if (el.getAttribute(name) === recs[name].en) el.setAttribute(name, recs[name].es);
    });
    ATTR_ORIG.delete(el);
  }
  function skipped(el) {
    if (SKIP_TAGS[el.nodeName] || ATTR_ONLY_TAGS[el.nodeName]) return true;
    if (el.hasAttribute && el.hasAttribute("data-no-i18n")) return true;
    var cl = el.classList;
    return !!(cl && (cl.contains("id") || cl.contains("mono")));
  }
  function insideSkipped(node) {
    var el = node.nodeType === 1 ? node : node.parentNode;
    return !!(el && el.closest && el.closest(SKIP_SELECTOR));
  }

  /* Iterative walk (firstChild/nextSibling): no recursion limits, no TreeWalker allocation. */
  function walk(root, onText, onElement) {
    if (root.nodeType === 3) { onText(root); return; }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    var node = root.nodeType === 9 ? root.documentElement : root;
    var start = node;
    while (node) {
      var descend = false;
      if (node.nodeType === 1) {
        if (SKIP_TAGS[node.nodeName] || (node.hasAttribute && node.hasAttribute("data-no-i18n"))) {
          descend = false;
        } else {
          onElement(node);
          descend = !skipped(node);
        }
      } else if (node.nodeType === 3) {
        onText(node);
      } else if (node.nodeType === 11) {
        descend = true;
      }
      if (descend && node.firstChild) { node = node.firstChild; continue; }
      while (node && node !== start && !node.nextSibling) node = node.parentNode;
      if (!node || node === start) break;
      node = node.nextSibling;
    }
  }

  function translateTree(root, lang) {
    root = root || document.body;
    if (lang === "en") walk(root, translateText, function (el) { translateAttrs(el); });
    else walk(root, restoreText, restoreAttrs);
  }

  function observeTranslations(root, getLang) {
    root = root || document.body;
    var busy = false;
    var obs = new MutationObserver(function (records) {
      if (busy || getLang() !== "en") return;
      busy = true;
      try {
        for (var i = 0; i < records.length; i++) {
          var r = records[i];
          if (r.type === "childList") {
            for (var j = 0; j < r.addedNodes.length; j++) {
              var n = r.addedNodes[j];
              if (!n.isConnected || insideSkipped(n.nodeType === 1 ? n.parentNode || n : n)) continue;
              translateTree(n, "en");
            }
          } else if (r.type === "characterData") {
            if (!insideSkipped(r.target)) translateText(r.target);
          } else if (r.type === "attributes") {
            var t = r.target;
            if (!(t.closest && t.closest("script,style,code,noscript,[data-no-i18n]"))) translateAttrs(t, r.attributeName);
          }
        }
      } finally {
        obs.takeRecords();  // drop the mutations we just made ourselves
        busy = false;
      }
    });
    obs.observe(root, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    return obs;
  }

  window.translateString = function (s) { var t = translateString(s); return t == null ? s : t; };
  window.translateTree = translateTree;
  window.observeTranslations = observeTranslations;
})();
