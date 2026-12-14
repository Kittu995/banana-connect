function formatINR(num) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2
  }).format(num || 0);
}

function recalculateBananaPayment() {
  const qtyInput = document.getElementById("calcQty");
  const qtyUnit = document.getElementById("calcQtyUnit");
  const priceInput = document.getElementById("calcPrice");
  const priceUnit = document.getElementById("calcPriceUnit");
  const transportInput = document.getElementById("calcTransport");
  const paidBySelect = document.getElementById("calcPaidBy");
  const deductionsInput = document.getElementById("calcDeductions");

  if (!qtyInput || !priceInput) return;

  const rawQty = parseFloat(qtyInput.value) || 0;
  const qtyKg = qtyUnit && qtyUnit.value === "tonne" ? rawQty * 1000 : rawQty;

  const rawPrice = parseFloat(priceInput.value) || 0;
  const pricePerKg = priceUnit && priceUnit.value === "tonne" ? rawPrice / 1000 : rawPrice;
  const pricePerTonne = pricePerKg * 1000;

  const totalAmount = qtyKg * pricePerKg;
  const transport = parseFloat(transportInput ? transportInput.value : 0) || 0;
  const paidBy = paidBySelect ? paidBySelect.value : "farmer";
  const deductions = parseFloat(deductionsInput ? deductionsInput.value : 0) || 0;

  const transportDeduction = paidBy === "farmer" ? transport : 0;
  const netPayment = Math.max(0, totalAmount - transportDeduction - deductions);

  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };

  setText("outQtyKg", `${qtyKg.toLocaleString("en-IN", { maximumFractionDigits: 2 })} kg`);
  setText("outPricePerKg", formatINR(pricePerKg));
  setText("outPricePerTonne", formatINR(pricePerTonne));
  setText("outTotalAmount", formatINR(totalAmount));
  setText("outTransport", `${formatINR(transport)} (${paidBy === "farmer" ? "Deducted from Farmer" : "Paid by Dealer"})`);
  setText("outDeductions", formatINR(deductions));
  setText("outFinalPayment", formatINR(netPayment));
}

function applyMarketPriceToCalc(pricePerKg) {
  const priceInput = document.getElementById("calcPrice");
  const priceUnit = document.getElementById("calcPriceUnit");
  if (priceInput && priceUnit) {
    priceUnit.value = "kg";
    priceInput.value = pricePerKg;
    recalculateBananaPayment();
  }
}

document.addEventListener("DOMContentLoaded", () => {
  [
    "calcQty",
    "calcQtyUnit",
    "calcPrice",
    "calcPriceUnit",
    "calcTransport",
    "calcPaidBy",
    "calcDeductions"
  ].forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener("input", recalculateBananaPayment);
      el.addEventListener("change", recalculateBananaPayment);
    }
  });
  recalculateBananaPayment();
});
