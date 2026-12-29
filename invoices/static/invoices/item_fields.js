document.addEventListener("DOMContentLoaded", function () {
  if (!document.getElementById("id_unit")) return;
  $("#id_unit").select2({ placeholder: "Wybierz jednostkę", width: "100%" });

  const unit = document.getElementById("id_unit");
  const contractTypes = document.getElementById("id_contract_types");
  const paragraph = document.getElementById("id_paragraph");

  const meter = document.getElementById("id_measurementSystemNumber");
  const info = document.getElementById("dataInfo");
  const label = document.querySelector('label[for="id_consumption"]');
  const originalLabel = label.textContent;
  const measures = JSON.parse(document.getElementById("bill-measures").textContent);
  const form = unit.form;
  let requestNumber = 0;
  let suggestion = "";

  function formatDate(value) {
    return value.split("-").reverse().join(".");
  }

  async function getData() {
    const current = ++requestNumber;
    const code = paragraph.selectedOptions[0]?.textContent.trim().slice(0, 7) || "";
    const utility = code.startsWith("4260");
    const fuel = code === "4210-03";
    for (const [id, visible] of [["divMeasurementSystemNumber", utility],
                                 ["divCounterReading", utility], ["divConsumption", utility || fuel]]) {
      const field = document.getElementById(id);
      field.hidden = !visible;
      field.querySelector("input").disabled = !visible;
    }
    const measure = measures[code];
    label.textContent = fuel ? "Ilość surowca" : measure ? originalLabel + " (" + measure + ")" : originalLabel;
    info.hidden = true;
    if (suggestion && meter.value === suggestion) meter.value = "";
    suggestion = "";
    if (!utility || !unit.value || !contractTypes.value) return;

    const params = new URLSearchParams({
      unit_id: unit.value, contractTypes_id: contractTypes.value, paragraph_id: paragraph.value
    });
    if (form.dataset.item) params.set("exclude", form.dataset.item);
    try {
      const response = await fetch(form.dataset.historyUrl + "?" + params);
      if (!response.ok) return;
      const data = await response.json();
      if (current !== requestNumber || !data.period_from || !data.period_to) return;
      const details = ["Ostatni okres: " + formatDate(data.period_from) + " – " + formatDate(data.period_to)];
      if (data.counterReading) details.push("Stan licznika: " + data.counterReading);
      if (data.consumption != null) details.push("Zużycie: " + String(data.consumption).replace(".", ",") + " " + (measure || ""));
      info.textContent = details.join(" · ");
      info.hidden = false;
      if (!form.dataset.item && !meter.value && data.measurementSystemNumber) {
        suggestion = data.measurementSystemNumber;
        meter.value = suggestion;
      }
    } catch (error) {
      console.warn("Nie udało się pobrać poprzedniego odczytu.", error);
    }
  }

  getData();
  $(unit).on("change", getData);
  contractTypes.addEventListener("change", getData);
  paragraph.addEventListener("change", getData);
});
