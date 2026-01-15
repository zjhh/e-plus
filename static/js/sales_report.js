// 銷售報表頁面腳本
document.addEventListener('DOMContentLoaded', () => {
  initDateRange();
  loadSalesReportStores();
  bindSalesReportEvents();
  fetchSalesReportData();
});

function initDateRange() {
  const startInput = document.getElementById('salesReportStartDate');
  const endInput = document.getElementById('salesReportEndDate');
  if (!startInput || !endInput) return;

  const today = new Date();
  const year = today.getFullYear();
  const month = today.getMonth();

  const firstDay = new Date(year, month, 1);

  startInput.value = firstDay.toISOString().split('T')[0];
  endInput.value = today.toISOString().split('T')[0];
}

function bindSalesReportEvents() {
  const searchBtn = document.getElementById('salesReportSearchBtn');
  const resetBtn = document.getElementById('salesReportResetBtn');
  const exportBtn = document.getElementById('salesReportExportBtn');

  if (searchBtn) {
    searchBtn.addEventListener('click', fetchSalesReportData);
  }
  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      initDateRange();
      const storeSelect = document.getElementById('salesReportStoreSelect');
      if (storeSelect) storeSelect.value = '';
      const salespersonInput = document.getElementById('salesReportSalespersonInput');
      if (salespersonInput) salespersonInput.value = '';
      fetchSalesReportData();
    });
  }
  if (exportBtn) {
    exportBtn.addEventListener('click', exportSalesReportData);
  }
}

function loadSalesReportStores() {
  const storeSelect = document.getElementById('salesReportStoreSelect');
  if (!storeSelect) return;

  fetch('/api/stores')
    .then((res) => res.json())
    .then((res) => {
      if (!res.success) return;
      const stores = res.data || res.stores || [];
      storeSelect.innerHTML = '<option value="">全部分店</option>';
      stores.forEach((store) => {
        const option = document.createElement('option');
        option.value = store.store_name;
        option.textContent = store.store_name;
        storeSelect.appendChild(option);
      });
    })
    .catch((err) => {
      console.error('載入分店列表失敗:', err);
    });
}

function getSalesReportFilters() {
  const startDate = document.getElementById('salesReportStartDate')?.value || '';
  const endDate = document.getElementById('salesReportEndDate')?.value || '';
  const store = document.getElementById('salesReportStoreSelect')?.value || '';
  const salesperson = document.getElementById('salesReportSalespersonInput')?.value.trim() || '';

  return { startDate, endDate, store, salesperson };
}

function fetchSalesReportData() {
  const tbody = document.getElementById('salesReportTableBody');
  const resultCount = document.getElementById('salesReportResultCount');
  const summaryPayment = document.getElementById('salesReportTotalPayment');
  const summaryPerformance = document.getElementById('salesReportTotalPerformance');
  const summaryRows = document.getElementById('salesReportTotalRows');

  if (!tbody) return;
  tbody.innerHTML = `
    <tr>
      <td colspan="13" class="text-center text-muted">
        <div class="spinner-border spinner-border-sm text-primary me-2" role="status"></div>
        讀取中，請稍候...
      </td>
    </tr>
  `;

  const { startDate, endDate, store, salesperson } = getSalesReportFilters();
  const params = new URLSearchParams();
  if (startDate) params.append('start_date', startDate);
  if (endDate) params.append('end_date', endDate);
  if (store) params.append('store', store);
  if (salesperson) params.append('salesperson', salesperson);

  fetch(`/api/reports/sales?${params.toString()}`, { method: 'GET' })
    .then((res) => res.json())
    .then((res) => {
      if (!res.success) {
        throw new Error(res.error || '查詢失敗');
      }
      renderSalesReportTable(res.data || []);
      updateSalesReportSummary(res.summary || {});
      if (resultCount) resultCount.textContent = res.summary?.rows ?? 0;
      if (summaryRows) summaryRows.textContent = res.summary?.rows ?? 0;
    })
    .catch((error) => {
      console.error('查詢銷售報表失敗:', error);
      tbody.innerHTML = `
        <tr>
          <td colspan="13" class="text-center text-danger">查詢失敗：${error.message || '未知錯誤'}</td>
        </tr>
      `;
      if (resultCount) resultCount.textContent = '0';
      if (summaryRows) summaryRows.textContent = '0';
      if (summaryPayment) summaryPayment.textContent = '$0';
      if (summaryPerformance) summaryPerformance.textContent = '$0';
    });
}

function renderSalesReportTable(data) {
  const tbody = document.getElementById('salesReportTableBody');
  if (!tbody) return;

  if (!data.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="13" class="text-center text-muted">沒有符合條件的資料</td>
      </tr>
    `;
    return;
  }

  const rowsHtml = data
    .map((item) => {
      return `
        <tr>
          <td>${item.bill_date || ''}</td>
          <td>${item.bill_number || ''}</td>
          <td>${item.document_type || ''}</td>
          <td>${item.store_name || ''}</td>
          <td>${item.item_category || ''}</td>
          <td>${item.item_code || ''}</td>
          <td>${item.item_name || ''}</td>
          <td>${item.consult_name || ''}</td>
          <td>${item.source || ''}</td>
          <td>${item.entry_category || ''}</td>
          <td class="text-end">${formatCurrency(item.payment_amount)}</td>
          <td class="text-end">${formatNumber(item.ratio)}</td>
          <td class="text-end">${formatCurrency(item.performance)}</td>
        </tr>
      `;
    })
    .join('');

  tbody.innerHTML = rowsHtml;
}

function updateSalesReportSummary(summary) {
  const summaryPayment = document.getElementById('salesReportTotalPayment');
  const summaryPerformance = document.getElementById('salesReportTotalPerformance');
  const summaryRows = document.getElementById('salesReportTotalRows');

  if (summaryPayment) summaryPayment.textContent = formatCurrency(summary.total_payment);
  if (summaryPerformance) summaryPerformance.textContent = formatCurrency(summary.total_performance);
  if (summaryRows) summaryRows.textContent = summary.rows ?? 0;
}

function exportSalesReportData() {
  const { startDate, endDate, store, salesperson } = getSalesReportFilters();
  const params = new URLSearchParams();
  if (startDate) params.append('start_date', startDate);
  if (endDate) params.append('end_date', endDate);
  if (store) params.append('store', store);
  if (salesperson) params.append('salesperson', salesperson);

  fetch(`/api/reports/sales/export?${params.toString()}`, {
    method: 'GET',
    headers: {
      Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    },
  })
    .then((response) => {
      if (!response.ok) {
        return response
          .json()
          .then((err) => {
            throw new Error(err.error || '匯出失敗');
          })
          .catch(() => {
            throw new Error('匯出失敗');
          });
      }
      return response.blob();
    })
    .then((blob) => {
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      const now = new Date();
      const timestamp = [
        now.getFullYear(),
        (now.getMonth() + 1).toString().padStart(2, '0'),
        now.getDate().toString().padStart(2, '0'),
        now.getHours().toString().padStart(2, '0'),
        now.getMinutes().toString().padStart(2, '0'),
        now.getSeconds().toString().padStart(2, '0'),
      ].join('');
      const storePart = store || '全部';
      link.href = url;
      link.download = `銷售報表_${timestamp}_${storePart}.xlsx`;
      document.body.appendChild(link);
      link.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(link);
    })
    .catch((error) => {
      console.error('匯出銷售報表失敗:', error);
      alert(error.message || '匯出失敗');
    });
}

function formatCurrency(value) {
  const num = Number(value || 0);
  return `$${num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function formatNumber(value) {
  const num = Number(value || 0);
  return num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

