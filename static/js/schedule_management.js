console.log('schedule_management.js loaded');

function fetchAppointmentById(id) {
    return fetch('/api/appointments/' + id)
        .then(res => res.json())
        .then(res => res.success ? res.data : null);
}

function fillEditModal(data) {
    var form = document.getElementById('editScheduleForm');
    if (!form) return;
    // 普通 input/text/number/date
    const fieldMap = [
        'customer_name', 'member_id', 'id_number', 'phone', 'appointment_date', 'appointment_time',
        'service_id', 'service_name', 'service_price', 'deposit_date',
        'deposit_amount', 'collection_amount', 'balance', 'referrer_name', 'register_date'
    ];
    fieldMap.forEach(function(key) {
        if (form.elements[key]) form.elements[key].value = data[key] || '';
    });
    // 性別 select
    if (form.elements['gender']) {
        form.elements['gender'].value = data.gender || '';
    }
    // 證件類別 select
    if (form.elements['id_type']) form.elements['id_type'].value = data.id_type || '';
    // 分店 select
    fetch('/api/stores')
        .then(res => res.json())
        .then(res => {
            var sel = document.getElementById('editStoreSelect');
            if (!sel) return;
            sel.innerHTML = '<option value="">請選擇分店</option>';
            if (res.success && res.data && res.data.length) {
                res.data.forEach(function(store) {
                    sel.innerHTML += `<option value="${store.id}"${data.store_id==store.id?' selected':''}>${store.store_name}</option>`;
                });
            }
        });
    // 備註 textarea
    if (form.elements['notes']) form.elements['notes'].value = data.notes || data.remark || '';
}

function bindActionButtons() {
    // 編輯按鈕
    document.querySelectorAll('.edit-btn').forEach(function(btn) {
        btn.onclick = function() {
            var id = this.getAttribute('data-id');
            fetchAppointmentById(id).then(function(data) {
                if (data) {
                    fillEditModal(data);
                    var modalEl = document.getElementById('editScheduleModal');
                    if (modalEl && typeof bootstrap !== 'undefined' && bootstrap.Modal) {
                        var modal = bootstrap.Modal.getOrCreateInstance(modalEl);
                        modal.show();
                        modalEl.setAttribute('data-edit-id', id);
                    }
                } else {
                    alert('查無資料');
                }
            });
        };
    });
    // 刪除按鈕
    document.querySelectorAll('.delete-btn').forEach(function(btn) {
        btn.onclick = function() {
            var id = this.getAttribute('data-id');
            if (confirm('確定要刪除這筆預約嗎？')) {
                fetch('/api/appointments/' + id, {
                    method: 'DELETE'
                })
                .then(res => res.json())
                .then(res => {
                    if (res.success) {
                        alert('刪除成功！');
                        var filterSelect = document.getElementById('filterStoreSelect');
                        var storeId = filterSelect ? filterSelect.value : '';
                        loadAppointments(storeId);
                    } else {
                        alert('刪除失敗：' + (res.error || '未知錯誤'));
                    }
                })
                .catch(err => {
                    alert('刪除失敗：' + err);
                });
            }
        };
    });
}

function loadAppointments(storeId) {
    fetch('/api/appointments')
        .then(res => res.json())
        .then(res => {
            var tbody = document.getElementById('scheduleTableBody');
            if (!tbody) return;
            tbody.innerHTML = '';
            var data = res.success && res.data ? res.data : [];
            // 分店篩選
            if (storeId) {
                data = data.filter(function(item) {
                    return String(item.store_id) === String(storeId);
                });
            }
            if (data.length) {
                data.forEach(function(item) {
                    tbody.innerHTML += `
                        <tr>
                            <td>${item.appointment_time || ''}</td>
                            <td>${item.customer_name || ''}</td>
                            <td>${item.customer_phone || ''}</td>
                            <td>${item.service_name || ''}</td>
                            <td>${item.room_name || ''}</td>
                            <td>${item.staff_name || ''}</td>
                            <td>${item.status || ''}</td>
                            <td>${item.notes || ''}</td>
                            <td>
                                <button class="btn btn-sm btn-outline-primary me-1 edit-btn" data-id="${item.id}"><i class="bi bi-pencil"></i> 編輯</button>
                                <button class="btn btn-sm btn-outline-danger delete-btn" data-id="${item.id}"><i class="bi bi-trash"></i> 刪除</button>
                            </td>
                        </tr>
                    `;
                });
            } else {
                tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted">暫無資料</td></tr>';
            }
            bindActionButtons();
        });
}

let serviceList = [];

function fetchServicesAndBindAutocomplete() {
    fetch('/api/services')
        .then(res => res.json())
        .then(res => {
            if (res.success && res.services) {
                serviceList = res.services;
                // 填充 datalist
                const idList = document.getElementById('serviceIdList');
                const nameList = document.getElementById('serviceNameList');
                if (idList && nameList) {
                    idList.innerHTML = serviceList.map(s => `<option value="${s.service_id}">${s.service_name}</option>`).join('');
                    nameList.innerHTML = serviceList.map(s => `<option value="${s.service_name}">${s.service_id}</option>`).join('');
                }
            }
        });
    // 綁定事件
    const idInput = document.getElementById('serviceIdInput');
    const nameInput = document.getElementById('serviceNameInput');
    const priceInput = document.querySelector('input[name="service_price"]');
    if (idInput) {
        idInput.addEventListener('change', function() {
            const found = serviceList.find(s => s.service_id === idInput.value);
            if (found) {
                if (nameInput) nameInput.value = found.service_name;
                if (priceInput) priceInput.value = found.price;
            }
        });
    }
    if (nameInput) {
        nameInput.addEventListener('change', function() {
            const found = serviceList.find(s => s.service_name === nameInput.value);
            if (found) {
                if (idInput) idInput.value = found.service_id;
                if (priceInput) priceInput.value = found.price;
            }
        });
    }
}

function bindServiceSearchDropdowns() {
    const idInput = document.getElementById('serviceIdInput');
    const nameInput = document.getElementById('serviceNameInput');
    const idResult = document.getElementById('serviceIdSearchResult');
    const nameResult = document.getElementById('serviceNameSearchResult');
    const priceInput = document.querySelector('input[name="service_price"]');

    // Helper: show/hide result
    function showResult(resultDiv, items) {
        if (!resultDiv) return;
        if (!items.length) {
            resultDiv.style.display = 'none';
            resultDiv.innerHTML = '';
            return;
        }
        resultDiv.innerHTML = items.map(s => `<button type="button" class="list-group-item list-group-item-action" data-id="${s.service_id}" data-name="${s.service_name}" data-price="${s.price}">${s.service_id} - ${s.service_name}</button>`).join('');
        resultDiv.style.display = 'block';
    }
    // Hide on click outside
    document.addEventListener('click', function(e) {
        if (!idResult.contains(e.target) && e.target !== idInput) idResult.style.display = 'none';
        if (!nameResult.contains(e.target) && e.target !== nameInput) nameResult.style.display = 'none';
    });
    // 服務編號輸入
    if (idInput && idResult) {
        idInput.addEventListener('input', function() {
            const val = idInput.value.trim().toLowerCase();
            if (!val) return showResult(idResult, []);
            const filtered = serviceList.filter(s => s.service_id.toLowerCase().includes(val) || s.service_name.toLowerCase().includes(val));
            showResult(idResult, filtered);
        });
        idResult.onclick = function(e) {
            const btn = e.target.closest('button');
            if (!btn) return;
            idInput.value = btn.getAttribute('data-id');
            if (nameInput) nameInput.value = btn.getAttribute('data-name');
            if (priceInput) priceInput.value = btn.getAttribute('data-price');
            idResult.style.display = 'none';
        };
    }
    // 服務名稱輸入
    if (nameInput && nameResult) {
        nameInput.addEventListener('input', function() {
            const val = nameInput.value.trim().toLowerCase();
            if (!val) return showResult(nameResult, []);
            const filtered = serviceList.filter(s => s.service_name.toLowerCase().includes(val) || s.service_id.toLowerCase().includes(val));
            showResult(nameResult, filtered);
        });
        nameResult.onclick = function(e) {
            const btn = e.target.closest('button');
            if (!btn) return;
            nameInput.value = btn.getAttribute('data-name');
            if (idInput) idInput.value = btn.getAttribute('data-id');
            if (priceInput) priceInput.value = btn.getAttribute('data-price');
            nameResult.style.display = 'none';
        };
    }
}

window.addEventListener('DOMContentLoaded', function() {
    fetchServicesAndBindAutocomplete();
    bindServiceSearchDropdowns();
    // 動態載入分店選項（filter）
    fetch('/api/stores')
        .then(res => res.json())
        .then(res => {
            var sel = document.getElementById('filterStoreSelect');
            if (!sel) return;
            sel.innerHTML = '<option value="">全部分店</option>';
            if (res.success && res.data && res.data.length) {
                res.data.forEach(function(store) {
                    sel.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                });
            } else {
                sel.innerHTML = '<option value="">無分店資料</option>';
            }
        });

    // 新增預約按鈕事件，顯示 modal 並載入分店選項
    var addBtn = document.getElementById('addScheduleBtn');
    if (addBtn) {
        addBtn.onclick = function() {
            console.log('新增預約 clicked');
            var modalEl = document.getElementById('newScheduleModal');
            if (modalEl) {
                // 檢查 bootstrap 是否加載
                if (typeof bootstrap !== 'undefined' && bootstrap.Modal) {
                    var modal = new bootstrap.Modal(modalEl);
                    modal.show();
                } else {
                    console.error('Bootstrap JS 未加載，無法顯示 modal');
                }
            } else {
                console.error('找不到 #newScheduleModal 元素');
            }
        };
    }

    // 動態載入分店選項（modal）
    var modalStoreSel = document.getElementById('newScheduleStoreSelect');
    if (modalStoreSel) {
        fetch('/api/stores')
            .then(res => res.json())
            .then(res => {
                modalStoreSel.innerHTML = '<option value="">請選擇分店</option>';
                if (res.success && res.data && res.data.length) {
                    res.data.forEach(function(store) {
                        modalStoreSel.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                    });
                } else {
                    modalStoreSel.innerHTML = '<option value="">無分店資料</option>';
                }
            });
    }

    // 新增預約 Modal 的『新增』按鈕事件
    var saveBtn = document.getElementById('saveScheduleBtn');
    if (saveBtn) {
        saveBtn.onclick = function() {
            var form = document.getElementById('newScheduleForm');
            if (form) {
                var formData = new FormData(form);
                var obj = {};
                formData.forEach((v, k) => obj[k] = v);
                // 必填欄位檢查
                if (!obj.customer_name || !obj.phone || !obj.store_id || !obj.appointment_date || !obj.appointment_time) {
                    alert('請填寫所有必填欄位（客戶姓名、聯絡電話、分店、預約日期、預約時間）');
                    return;
                }
                // 發送到後端
                fetch('/api/appointments', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify(obj)
                })
                .then(res => res.json())
                .then(res => {
                    if (res.success) {
                        // 關閉 modal
                        var modalEl = document.getElementById('newScheduleModal');
                        if (modalEl && typeof bootstrap !== 'undefined' && bootstrap.Modal) {
                            var modal = bootstrap.Modal.getOrCreateInstance(modalEl);
                            modal.hide();
                        }
                        alert('預約已新增成功！');
                        var filterSelect = document.getElementById('filterStoreSelect');
                        var storeId = filterSelect ? filterSelect.value : '';
                        loadAppointments(storeId);
                    } else {
                        alert('新增失敗：' + (res.error || '未知錯誤'));
                    }
                })
                .catch(err => {
                    alert('新增失敗：' + err);
                });
            } else {
                console.log('找不到表單');
            }
        };
    }

    var filterSelect = document.getElementById('filterStoreSelect');
    if (filterSelect) {
        filterSelect.addEventListener('change', function() {
            loadAppointments(this.value);
        });
    }
    loadAppointments();

    // 儲存編輯
    var saveEditBtn = document.getElementById('saveEditScheduleBtn');
    if (saveEditBtn) {
        saveEditBtn.onclick = function() {
            var modalEl = document.getElementById('editScheduleModal');
            var id = modalEl ? modalEl.getAttribute('data-edit-id') : null;
            var form = document.getElementById('editScheduleForm');
            if (!id || !form) return;
            var formData = new FormData(form);
            var obj = {};
            formData.forEach((v, k) => obj[k] = v);
            fetch('/api/appointments/' + id, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(obj)
            })
            .then(res => res.json())
            .then(res => {
                if (res.success) {
                    var modal = bootstrap.Modal.getOrCreateInstance(modalEl);
                    modal.hide();
                    alert('修改成功！');
                    var filterSelect = document.getElementById('filterStoreSelect');
                    var storeId = filterSelect ? filterSelect.value : '';
                    loadAppointments(storeId);
                } else {
                    alert('修改失敗：' + (res.error || '未知錯誤'));
                }
            })
            .catch(err => {
                alert('修改失敗：' + err);
            });
        };
    }

    // 上午/下午篩選功能
    var periodFilter = document.getElementById('timeSlotPeriodFilter');
    function isAM(timeStr) {
        // 09:00-12:45
        const [h, m] = timeStr.split(':').map(Number);
        const min = h * 60 + m;
        return min >= 9 * 60 && min <= 12 * 60 + 45;
    }
    function isPM(timeStr) {
        // 13:00-17:15
        const [h, m] = timeStr.split(':').map(Number);
        const min = h * 60 + m;
        return min >= 13 * 60 && min <= 17 * 60 + 15;
    }
    function generateTimeSlots(period) {
        const tbody = document.getElementById('timeSlotTableBody');
        if (!tbody) return;
        tbody.innerHTML = '';
        // 取得所有分店資料
        let stores = [];
        fetch('/api/stores').then(res=>res.json()).then(res=>{
            if(res.success && res.data) stores = res.data;
            // 取得所有時段資料
            fetch('/api/time_slots').then(res2=>res2.json()).then(res2=>{
                let slots = res2.success && res2.data ? res2.data : [];
                // 過濾時段
                let filtered = slots.filter(slot => {
                    if (!period) return true;
                    const [h, m] = slot.slot_time.split(':').map(Number);
                    const min = h * 60 + m;
                    if (period === 'am') return min >= 9 * 60 && min <= 12 * 60 + 45;
                    if (period === 'pm') return min >= 13 * 60 && min <= 17 * 60 + 15;
                    return true;
                });
                if (filtered.length) {
                    filtered.forEach(slot => {
                        const storeName = stores.find(s=>String(s.id)===String(slot.store_id))?.store_name || '';
                        tbody.innerHTML += `
                            <tr data-id="${slot.id}">
                                <td>${slot.slot_time}</td>
                                <td>${storeName}</td>
                                <td>${slot.room_count}</td>
                                <td>${slot.max_appointments}</td>
                                <td>
                                    <div class='d-flex gap-1'>
                                        <button class='btn btn-outline-primary btn-sm d-flex align-items-center justify-content-center flex-row time-slot-edit-btn' style='min-width:60px;gap:4px;white-space:nowrap;flex-direction:row !important;' data-id="${slot.id}"><i class='bi bi-pencil me-1' style='font-size:1.2em;'></i><span style='line-height:1;'>編輯</span></button>
                                        <button class='btn btn-outline-danger btn-sm d-flex align-items-center justify-content-center flex-row time-slot-delete-btn' style='min-width:60px;gap:4px;white-space:nowrap;flex-direction:row !important;' data-id="${slot.id}"><i class='bi bi-trash me-1' style='font-size:1.2em;'></i><span style='line-height:1;'>刪除</span></button>
                                    </div>
                                </td>
                            </tr>
                        `;
                    });
                } else {
                    tbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted">暫無時段資料</td></tr>';
                }
            });
        });
    }
    if (periodFilter) {
        periodFilter.addEventListener('change', function() {
            generateTimeSlots(this.value);
        });
    }
    generateTimeSlots();

    // 新增時段 Modal 分店下拉選單自動載入
    var timeSlotStoreSel = document.querySelector('#addTimeSlotModal select[name="store_id"]');
    if (timeSlotStoreSel) {
        fetch('/api/stores')
            .then(res => res.json())
            .then(res => {
                timeSlotStoreSel.innerHTML = '<option value="">請選擇分店</option>';
                if (res.success && res.data && res.data.length) {
                    res.data.forEach(function(store) {
                        timeSlotStoreSel.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                    });
                } else {
                    timeSlotStoreSel.innerHTML = '<option value="">無分店資料</option>';
                }
            });
    }

    // 新增預約時段 Modal 的『新增』按鈕事件
    var addTimeSlotBtn = document.getElementById('addTimeSlotBtn');
    if (addTimeSlotBtn) {
        addTimeSlotBtn.onclick = function() {
            var form = document.getElementById('newTimeSlotForm');
            if (!form) return;
            var formData = new FormData(form);
            var obj = {};
            formData.forEach((v, k) => obj[k] = v);
            // 必填欄位檢查
            if (!obj.slot_time || !obj.store_id || !obj.room_count || !obj.max_appointments) {
                alert('請填寫所有欄位');
                return;
            }
            // 這裡可串接API，暫時console.log
            console.log('新增預約時段:', obj);
            // 關閉modal與重置表單
            var modalEl = document.getElementById('addTimeSlotModal');
            if (modalEl && typeof bootstrap !== 'undefined' && bootstrap.Modal) {
                var modal = bootstrap.Modal.getOrCreateInstance(modalEl);
                modal.hide();
            }
            form.reset();
            alert('預約時段已新增（僅前端示範）');
        };
    }

    // 編輯時段儲存
    const saveEditBtn = document.getElementById('saveEditTimeSlotBtn');
    if (saveEditBtn) {
        saveEditBtn.onclick = function() {
            const id = document.getElementById('editTimeSlotId').value;
            const slot_time = document.getElementById('editSlotTime').value.trim();
            const store_id = document.getElementById('editTimeSlotStore').value;
            const room_count = document.getElementById('editRoomCount').value;
            const max_appointments = document.getElementById('editMaxAppointments').value;
            if (!slot_time || !store_id || !room_count || !max_appointments) {
                alert('所有欄位皆為必填');
                return;
            }
            fetch(`/api/time_slots/${id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ slot_time, store_id, room_count, max_appointments })
            })
            .then(res=>res.json())
            .then(res=>{
                if(res.success){
                    bootstrap.Modal.getInstance(document.getElementById('editTimeSlotModal')).hide();
                    generateTimeSlots();
                }else{
                    alert('更新失敗: ' + (res.error||'未知錯誤'));
                }
            });
        };
    }
}); 