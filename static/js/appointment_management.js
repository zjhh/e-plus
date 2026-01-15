// 全域變數
var currentDate = new Date();
var dateDisplay = document.getElementById('appointmentCurrentDate');

// 將全域變數設為全域可存取
window.currentDate = currentDate;

// 日期切換按鈕邏輯
const prevBtn = document.getElementById('appointmentPrevDayBtn');
const todayBtn = document.getElementById('appointmentTodayBtn');
const nextBtn = document.getElementById('appointmentNextDayBtn');

function formatDateDisplay(date) {
    return `${date.getFullYear()}年${date.getMonth()+1}月${date.getDate()}日`;
}

function getCurrentDateStr() {
    return `${currentDate.getFullYear()}-${String(currentDate.getMonth()+1).padStart(2,'0')}-${String(currentDate.getDate()).padStart(2,'0')}`;
}

window.getCurrentDateStr = getCurrentDateStr;

function refreshDateDisplay() {
    if(dateDisplay) dateDisplay.textContent = formatDateDisplay(currentDate);
    loadAppointmentsForDate(currentDate);
}

function loadAppointmentsForDate(date) {
                    var filterSelect = document.getElementById('filterStoreSelect');
                    var storeId = filterSelect ? filterSelect.value : '';
    var periodFilter = document.getElementById('timeSlotPeriodFilter');
    var period = periodFilter ? periodFilter.value : '';
    // 使用傳入的日期參數，而不是全域的 currentDate
    var dateStr = `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
    console.log('載入指定日期的時段資料:', dateStr, '分店:', storeId, '時段:', period);
    generateTimeSlots(period, date);
}

if(todayBtn) todayBtn.onclick = function() {
    currentDate = new Date();
    refreshDateDisplay();
};

if(prevBtn) prevBtn.onclick = function() {
    currentDate.setDate(currentDate.getDate() - 1);
    refreshDateDisplay();
};

if(nextBtn) nextBtn.onclick = function() {
    currentDate.setDate(currentDate.getDate() + 1);
    refreshDateDisplay();
};

// 載入時段資料
function generateTimeSlots(period, date) {
    const tbody = document.getElementById('timeSlotTableBody');
    if (!tbody) return;
    tbody.innerHTML = '';
    
                    var filterSelect = document.getElementById('filterStoreSelect');
                    var storeId = filterSelect ? filterSelect.value : '';
    var dateStr = date ? `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}` : (window.getCurrentDateStr ? window.getCurrentDateStr() : '');
    console.log('載入時段資料，日期:', dateStr, '分店:', storeId, '時段:', period);
    
    let stores = [];
    fetch('/api/stores').then(res=>res.json()).then(res=>{
        if(res.success && res.data) stores = res.data;
        let url = '/api/time_slots';
        if(dateStr) url += '?date=' + encodeURIComponent(dateStr);
        fetch(url).then(res2=>res2.json()).then(res2=>{
            let slots = res2.success && res2.data ? res2.data : [];
            // 后端已经根据用户权限过滤了时段，这里不需要再次过滤
            // 如果前端有分店筛选，则应用筛选
            if(storeId) slots = slots.filter(slot => String(slot.store_id) === String(storeId));
            let filtered = slots.filter(slot => {
                if (!period) return true;
                const [h, m] = slot.slot_time.split(':').map(Number);
                const min = h * 60 + m;
                if (period === 'am') return min >= 9 * 60 && min <= 12 * 60 + 45;
                if (period === 'pm') return min >= 14 * 60 && min <= 17 * 60 + 15;
                return true;
            });
            const uniqueMap = {};
            filtered.forEach(slot => {
                let time = slot.slot_time ? slot.slot_time.split('-')[0] : '';
                const key = time;
                if (!uniqueMap[key]) uniqueMap[key] = slot;
            });
            const uniqueSlots = Object.values(uniqueMap);
            tbody.innerHTML = '';
            if (uniqueSlots.length) {
                uniqueSlots.forEach(slot => {
                    const startTime = slot.slot_start_time || (slot.slot_time ? slot.slot_time.split('-')[0] : '');
                    const booked = slot.booked_count || 0;
                    const max = slot.max_appointments || 0;
                    const available = max - booked;
                    const availableCell = available === 0
                        ? `<td style='background:yellow;font-weight:bold;'>${available}</td>`
                        : `<td>${available}</td>`;
                    
                    // 只有當可預約數量 > 0 時才顯示新增預約按鈕
                    const addAppointmentButton = available > 0 
                        ? `<button class="btn btn-outline-success btn-sm ms-2 add-appointment-btn btn-create-appointment" data-slot-time="${startTime}" data-store-id="${slot.store_id}"><i class="bi bi-plus-circle"></i> 新增預約</button>`
                        : '';
                    
                    tbody.innerHTML += `
                        <tr data-id="${slot.id}">
                            <td>
                                <span>${startTime}</span>
                                ${addAppointmentButton}
                            </td>
                            ${availableCell}
                            <td>${booked}</td>
                            <td>${max}</td>
                            <td>
                                <div class='d-flex gap-1'>
                                    <button class='btn btn-outline-primary btn-sm d-flex align-items-center justify-content-center flex-row time-slot-edit-btn btn-edit-appointment' style='min-width:60px;gap:4px;white-space:nowrap;flex-direction:row !important;' data-id="${slot.id}"><i class='bi bi-pencil me-1' style='font-size:1.2em;'></i><span style='line-height:1;'>編輯</span></button>
                                    <button class='btn btn-outline-danger btn-sm d-flex align-items-center justify-content-center flex-row time-slot-delete-btn btn-delete-appointment' style='min-width:60px;gap:4px;white-space:nowrap;flex-direction:row !important;' data-id="${slot.id}"><i class='bi bi-trash me-1' style='font-size:1.2em;'></i><span style='line-height:1;'>刪除</span></button>
                                </div>
                            </td>
                        </tr>
                    `;
                });
                bindActionButtons();
                document.querySelectorAll('.add-appointment-btn').forEach(btn => {
                    btn.onclick = function() {
                        console.log('新增預約按鈕被點擊');
                        const slotTime = this.getAttribute('data-slot-time');
                        const storeId = this.getAttribute('data-store-id');
                        console.log('時段:', slotTime, '分店:', storeId);
                        var modal = new bootstrap.Modal(document.getElementById('newAppointmentModal'));
                        modal.show();
                        document.querySelector('#newAppointmentForm input[name="appointment_time"]').value = slotTime;
                        document.querySelector('#newAppointmentForm select[name="store_id"]').value = storeId;
                        document.querySelector('#newAppointmentForm input[name="appointment_date"]').value = getCurrentDateStr();
                        console.log('新增預約Modal已開啟');
                    };
                });
            } else {
                tbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted">暫無時段資料</td></tr>';
            }
            // 在表格渲染完成後呼叫權限過濾函數
            setTimeout(() => {
                if (typeof applySectionCrudPermissions === 'function') {
                    applySectionCrudPermissions('appointment');
                }
            }, 100);
        });
    }).catch(err => {
        console.error('載入時段資料失敗:', err);
        tbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted">載入失敗</td></tr>';
    });
}

// 將 generateTimeSlots 函數設為全域可存取
window.generateTimeSlots = generateTimeSlots;

// 綁定按鈕事件
function bindActionButtons() {
    const timeSlotDeleteButtons = document.querySelectorAll('.time-slot-delete-btn');
    const timeSlotEditButtons = document.querySelectorAll('.time-slot-edit-btn');
    
    console.log('bindActionButtons called - found buttons:', {
        timeSlotDeleteButtons: timeSlotDeleteButtons.length,
        timeSlotEditButtons: timeSlotEditButtons.length
    });
    
    // 綁定時段編輯按鈕
    timeSlotEditButtons.forEach(btn => {
        btn.onclick = function() {
            const id = this.getAttribute('data-id');
            console.log('編輯時段按鈕被點擊，ID:', id);
            
            // 載入時段資料
            fetch(`/api/time_slots/${id}`)
            .then(res => res.json())
            .then(res => {
                    console.log('時段資料API回應:', res);
                    if (res.success && res.data) {
                        const slot = res.data;
                        
                        // 填充表單
                        document.getElementById('editTimeSlotId').value = slot.id;
                        document.getElementById('editSlotTime').value = (slot.slot_time && String(slot.slot_time)) || '';
                        // 若後端原值為空，提供合理預設避免提交 400
                        document.getElementById('editRoomCount').value = (slot.room_count && String(slot.room_count)) || '1';
                        document.getElementById('editMaxAppointments').value = (slot.max_appointments && String(slot.max_appointments)) || '1';
                        
                        // 將 store_id 保存到表單的隱藏字段或 data 屬性中
                        const form = document.getElementById('editTimeSlotForm');
                        if (form && slot.store_id) {
                            // 使用隱藏字段保存原始 store_id
                            let hiddenStoreId = document.getElementById('editTimeSlotStoreIdHidden');
                            if (!hiddenStoreId) {
                                hiddenStoreId = document.createElement('input');
                                hiddenStoreId.type = 'hidden';
                                hiddenStoreId.id = 'editTimeSlotStoreIdHidden';
                                hiddenStoreId.name = 'store_id';
                                form.appendChild(hiddenStoreId);
                            }
                            hiddenStoreId.value = slot.store_id;
                            console.log('已保存原始 store_id 到隱藏字段:', slot.store_id);
                        }
                        
                        // 載入分店資料並設定選中的分店
                        fetch('/api/stores')
                            .then(storeRes => storeRes.json())
                            .then(storeRes => {
                                const storeSelect = document.getElementById('editTimeSlotStore');
                                storeSelect.innerHTML = '<option value="">請選擇分店</option>';
                                if (storeRes.success && storeRes.data) {
                                    storeRes.data.forEach(store => {
                                        const option = document.createElement('option');
                                        option.value = store.id;
                                        option.textContent = store.store_name;
                                        if (store.id == slot.store_id) {
                                            option.selected = true;
                                        }
                                        storeSelect.appendChild(option);
                                    });
                                }
                                
                                // 禁用分店選擇欄位
                                storeSelect.disabled = true;
                                console.log('已禁用分店選擇欄位，store_id:', slot.store_id);
                                
                                // 開啟編輯Modal
                                var modal = new bootstrap.Modal(document.getElementById('editTimeSlotModal'));
                                modal.show();
                                console.log('編輯時段Modal已開啟');
                            });
                } else {
                        alert('載入時段資料失敗: ' + (res.error || '未知錯誤'));
                }
            })
            .catch(err => {
                    console.error('載入時段資料失敗:', err);
                    alert('載入時段資料失敗: 網路錯誤');
            });
        };
    });
    
    // 綁定時段刪除按鈕
    timeSlotDeleteButtons.forEach(btn => {
        btn.onclick = function() {
            const id = this.getAttribute('data-id');
            if(confirm('確定要刪除這個時段嗎？')){
                fetch(`/api/time_slots/${id}`, {method:'DELETE'})
            .then(res=>res.json())
            .then(res=>{
                if(res.success){
                            alert('刪除成功');
                            var periodFilter = document.getElementById('timeSlotPeriodFilter');
                            var period = periodFilter ? periodFilter.value : '';
                            generateTimeSlots(period, currentDate);
                }else{
                            alert('刪除失敗: '+(res.error||'未知錯誤'));
                }
            })
            .catch(err => {
                        console.error('刪除時段失敗:', err);
                        alert('刪除失敗: 網路錯誤');
                    });
            }
        };
    });
}

// 載入服務資料並綁定搜尋功能
    function fetchServicesAndBindAutocomplete() {
        fetch('/api/services')
            .then(res => res.json())
            .then(res => {
                if (res.success && res.data) {
                    window.serviceList = res.data;
                console.log('服務資料載入完成:', res.data.length, '筆');
            }
        })
        .catch(err => {
            console.error('載入服務資料失敗:', err);
        });
}

// 綁定服務搜尋功能
function bindServiceSearch() {
    console.log('bindServiceSearch 被呼叫');
    
    // 服務編號搜尋
    const searchServiceIdBtn = document.getElementById('searchServiceIdBtn');
    const serviceIdInput = document.getElementById('serviceIdInput');
    const serviceIdResult = document.getElementById('serviceIdSearchResult');
    
    console.log('找到元素:', {
        searchServiceIdBtn: !!searchServiceIdBtn,
        serviceIdInput: !!serviceIdInput,
        serviceIdResult: !!serviceIdResult,
        serviceList: !!window.serviceList
    });
    
    if (searchServiceIdBtn && serviceIdInput && serviceIdResult) {
            searchServiceIdBtn.onclick = function() {
            console.log('服務編號搜尋按鈕被點擊');
            const val = serviceIdInput.value.trim().toLowerCase();
            if (!val) {
                console.log('搜尋關鍵字為空');
                return;
            }
            
            // 使用API搜尋而不是本地搜尋
            fetch(`/api/services?search=${encodeURIComponent(val)}`)
                .then(response => response.json())
                .then(data => {
                    console.log('=== API回應開始 ===');
                    console.log('完整API回應:', JSON.stringify(data, null, 2));
                    console.log('data.success:', data.success);
                    console.log('data.data:', data.data);
                    console.log('data.data type:', typeof data.data);
                    console.log('data.data isArray:', Array.isArray(data.data));
                    console.log('data.data length:', data.data ? data.data.length : 'undefined');
                    console.log('=== API回應結束 ===');
                    
                    // 簡化條件判斷
                    if (data.success && data.data && data.data.length > 0) {
                        const filtered = data.data;
                        console.log('✅ 搜尋成功，找到結果:', filtered.length, '筆');
                        console.log('搜尋結果詳情:', filtered);
                        
                        // 移除舊的搜尋結果
                        const oldResult = document.getElementById('serviceIdSearchResult');
                        if (oldResult) {
                            oldResult.remove();
                        }
                        
                        const resultHTML = filtered.map(s => 
                            `<button type="button" class="list-group-item list-group-item-action" 
                             data-id="${s.service_id}" data-name="${s.service_name}" data-price="${s.price}">
                             ${s.service_id} - ${s.service_name} - $${s.price}
                             </button>`
                        ).join('');
                        
                        console.log('生成的HTML:', resultHTML);
                        
                        // 創建新的搜尋結果容器
                        const newResult = document.createElement('div');
                        newResult.id = 'serviceIdSearchResult';
                        newResult.className = 'list-group';
                        newResult.innerHTML = resultHTML;
                        
                        // 設定樣式
                        newResult.style.position = 'absolute';
                        newResult.style.zIndex = '99999';
                        newResult.style.backgroundColor = 'white';
                        newResult.style.border = '1px solid #ccc';
                        newResult.style.borderRadius = '4px';
                        newResult.style.maxHeight = '200px';
                        newResult.style.overflowY = 'auto';
                        newResult.style.boxShadow = '0 4px 8px rgba(0,0,0,0.1)';
                        newResult.style.width = '100%';
                        
                        // 計算位置
                        const inputGroup = serviceIdInput.closest('.input-group');
                        const rect = inputGroup.getBoundingClientRect();
                        newResult.style.left = rect.left + 'px';
                        newResult.style.top = (rect.bottom + 5) + 'px';
                        newResult.style.width = rect.width + 'px';
                        
                        // 附加到body
                        document.body.appendChild(newResult);
                        
                        console.log('✅ 搜尋結果已顯示，位置:', rect.left, rect.bottom);
                        console.log('元素樣式:', {
                            display: newResult.style.display,
                            position: newResult.style.position,
                            zIndex: newResult.style.zIndex,
                            backgroundColor: newResult.style.backgroundColor
                        });
                        
                        // 綁定點擊事件
                        newResult.addEventListener('click', function(e) {
                            const btn = e.target.closest('button');
                            if (btn) {
                                serviceIdInput.value = btn.getAttribute('data-id');
                                document.getElementById('serviceNameInput').value = btn.getAttribute('data-name');
                                document.querySelector('input[name="service_price"]').value = btn.getAttribute('data-price');
                                newResult.remove();
                            }
                        });
                        
                        // 點擊外部隱藏
                        setTimeout(() => {
                            document.addEventListener('click', function hideResult(e) {
                                if (!newResult.contains(e.target) && !serviceIdInput.contains(e.target) && !searchServiceIdBtn.contains(e.target)) {
                                    newResult.remove();
                                    document.removeEventListener('click', hideResult);
                                }
                            });
                        }, 100);
                        
                    } else {
                        console.log('❌ 沒有搜尋結果或API回應格式錯誤');
                        console.log('data.success:', data.success);
                        console.log('data.data:', data.data);
                        console.log('data.data type:', typeof data.data);
                        console.log('data.data length:', data.data ? data.data.length : 'undefined');
                        
                        // 顯示無結果訊息
                        const oldResult = document.getElementById('serviceIdSearchResult');
                        if (oldResult) {
                            oldResult.remove();
                        }
                        
                        const newResult = document.createElement('div');
                        newResult.id = 'serviceIdSearchResult';
                        newResult.className = 'list-group';
                        newResult.innerHTML = '<div class="list-group-item text-muted">沒有找到相關服務</div>';
                        
                        newResult.style.position = 'absolute';
                        newResult.style.zIndex = '99999';
                        newResult.style.backgroundColor = 'white';
                        newResult.style.border = '1px solid #ccc';
                        newResult.style.borderRadius = '4px';
                        newResult.style.width = '100%';
                        
                        const inputGroup = serviceIdInput.closest('.input-group');
                        const rect = inputGroup.getBoundingClientRect();
                        newResult.style.left = rect.left + 'px';
                        newResult.style.top = (rect.bottom + 5) + 'px';
                        newResult.style.width = rect.width + 'px';
                        
                        document.body.appendChild(newResult);
                        console.log('❌ 沒有搜尋結果，顯示無結果訊息');
                    }
                })
                .catch(error => {
                    console.error('❌ 搜尋服務失敗:', error);
                    alert('搜尋服務時發生錯誤');
                });
        };
        
        // 點選結果
        serviceIdResult.onclick = function(e) {
                const btn = e.target.closest('button');
                if (!btn) return;
            
            serviceIdInput.value = btn.getAttribute('data-id');
            document.getElementById('serviceNameInput').value = btn.getAttribute('data-name');
            document.querySelector('input[name="service_price"]').value = btn.getAttribute('data-price');
            serviceIdResult.style.display = 'none';
        };
    }
    
    // 服務名稱搜尋
    const searchServiceNameBtn = document.getElementById('searchServiceNameBtn');
    const serviceNameInput = document.getElementById('serviceNameInput');
    const serviceNameResult = document.getElementById('serviceNameSearchResult');
    
    if (searchServiceNameBtn && serviceNameInput && serviceNameResult) {
        searchServiceNameBtn.onclick = function() {
            const val = serviceNameInput.value.trim().toLowerCase();
            if (!val || !window.serviceList) return;
            
            const filtered = window.serviceList.filter(s => 
                s.service_name.toLowerCase().includes(val) || 
                s.service_id.toLowerCase().includes(val)
            );
            
            if (filtered.length > 0) {
                serviceNameResult.innerHTML = filtered.map(s => 
                    `<button type="button" class="list-group-item list-group-item-action" 
                     data-id="${s.service_id}" data-name="${s.service_name}" data-price="${s.price}">
                     ${s.service_id} - ${s.service_name}
                     </button>`
                ).join('');
                serviceNameResult.style.display = 'block';
            } else {
                serviceNameResult.style.display = 'none';
            }
        };
        
        // 點選結果
        serviceNameResult.onclick = function(e) {
                const btn = e.target.closest('button');
                if (!btn) return;
            
            serviceNameInput.value = btn.getAttribute('data-name');
            document.getElementById('serviceIdInput').value = btn.getAttribute('data-id');
            document.querySelector('input[name="service_price"]').value = btn.getAttribute('data-price');
            serviceNameResult.style.display = 'none';
        };
    }
    
    // 點擊外部隱藏搜尋結果
    document.addEventListener('click', function(e) {
        if ((!serviceIdInput || !serviceIdInput.contains(e.target)) && (!serviceIdResult || !serviceIdResult.contains(e.target))) {
            if (serviceIdResult) serviceIdResult.style.display = 'none';
        }
        if ((!serviceNameInput || !serviceNameInput.contains(e.target)) && (!serviceNameResult || !serviceNameResult.contains(e.target))) {
            if (serviceNameResult) serviceNameResult.style.display = 'none';
        }
    });
}

// 載入分店資料到新增預約Modal
function loadStoresToModal() {
    const modalStoreSelect = document.getElementById('newAppointmentStoreSelect');
    if (modalStoreSelect) {
        // 先获取用户权限，然后根据权限过滤分店
        Promise.all([
            fetch('/api/stores').then(res => res.json()),
            fetch('/api/my_permissions').then(res => res.json())
        ]).then(([storesRes, permissionsRes]) => {
            modalStoreSelect.innerHTML = '<option value="">請選擇分店</option>';
            
            if (storesRes.success && storesRes.data && storesRes.data.length) {
                let availableStores = storesRes.data;
                
                // 如果用户有特定分店权限，只显示该分店
                if (permissionsRes.success && permissionsRes.user_info && permissionsRes.user_info.store_id) {
                    const userStoreId = permissionsRes.user_info.store_id;
                    availableStores = storesRes.data.filter(store => store.id == userStoreId);
                    if (availableStores.length === 1) {
                        // 设置默认值并禁用选择器
                        modalStoreSelect.value = availableStores[0].id;
                        modalStoreSelect.disabled = true;
                        console.log('Modal分店已設定為:', availableStores[0].store_name, '並已禁用');
                    }
                }
                
                availableStores.forEach(function(store) {
                    modalStoreSelect.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                });
            }
        }).catch(err => {
            console.error('載入分店資料失敗:', err);
            modalStoreSelect.innerHTML = '<option value="">載入失敗</option>';
        });
    }
}

// 頁面載入時初始化
window.addEventListener('DOMContentLoaded', function() {
    // 載入服務資料
    fetchServicesAndBindAutocomplete();
    
    // 載入分店資料到下拉選單
                    var filterSelect = document.getElementById('filterStoreSelect');
    if (filterSelect) {
        console.log('開始載入分店資料...');
        // 先获取用户权限，然后根据权限过滤分店
        Promise.all([
            fetch('/api/stores').then(r => r.json()),
            fetch('/api/my_permissions').then(r => r.json())
        ]).then(([storesRes, permissionsRes]) => {
            console.log('分店API回應:', storesRes);
            console.log('權限API回應:', permissionsRes);
            filterSelect.innerHTML = '';
            
            // 添加"全部"选项
            filterSelect.innerHTML += '<option value="">全部</option>';
            
            if (storesRes.success && storesRes.data && storesRes.data.length) {
                let availableStores = storesRes.data;
                
                // 如果用户有特定分店权限，只显示该分店
                if (permissionsRes.success && permissionsRes.user_info && permissionsRes.user_info.store_id) {
                    const userStoreId = permissionsRes.user_info.store_id;
                    availableStores = storesRes.data.filter(store => store.id == userStoreId);
                    console.log('用戶分店權限:', userStoreId, '可用分店:', availableStores.length);
                    
                    if (availableStores.length === 1) {
                        // 设置默认值并禁用选择器
                        filterSelect.value = availableStores[0].id;
                        filterSelect.disabled = true;
                        console.log('主分店選擇器已設定為:', availableStores[0].store_name, '並已禁用');
                    }
                }
                
                console.log('找到分店資料:', availableStores.length, '筆');
                availableStores.forEach(function(store) {
                    console.log('新增分店選項:', store.id, store.store_name);
                    filterSelect.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                });
                // 如果用户没有特定分店权限，設定預設值為"全部"
                if (availableStores.length > 0 && !filterSelect.disabled) {
                    filterSelect.value = '';
                    console.log('分店資料載入完成，預設為全部');
                }
            } else {
                console.log('無分店資料或API回應格式錯誤');
                filterSelect.innerHTML = '<option value="">無分店資料</option>';
            }
            // 載入分店資料後，初始化日期顯示和載入資料
            refreshDateDisplay();
        }).catch(err => {
            console.error('載入分店資料失敗:', err);
            filterSelect.innerHTML = '<option value="">載入失敗</option>';
            refreshDateDisplay();
        });
    } else {
        console.log('找不到分店下拉選單元素');
        // 如果沒有分店下拉選單，直接初始化
        refreshDateDisplay();
    }
    
    // 載入分店資料到Modal
    loadStoresToModal();
    
    // 頁面載入時呼叫權限過濾函數
    setTimeout(() => {
        if (typeof applySectionCrudPermissions === 'function') {
            applySectionCrudPermissions('appointment');
        }
    }, 500);
    
    // 新增預約Modal開啟時設定預設值
    const newAppointmentModal = document.getElementById('newAppointmentModal');
    if (newAppointmentModal) {
        console.log('找到新增預約Modal元素，準備綁定事件');
        
        // 使用多種事件來確保能正確觸發
        newAppointmentModal.addEventListener('show.bs.modal', function() {
            console.log('Modal show.bs.modal 事件觸發');
            setupModalDefaults();
        });
        
        newAppointmentModal.addEventListener('shown.bs.modal', function() {
            console.log('Modal shown.bs.modal 事件觸發');
            setupModalDefaults();
        });
        
        function setupModalDefaults() {
            console.log('設定Modal預設值');
            
            // 設定預設日期
            const dateInput = document.querySelector('#newAppointmentForm input[name="appointment_date"]');
            if (dateInput) dateInput.value = getCurrentDateStr();
            
            // 設定預設分店 - 确保分店选择器有值
            const storeSelect = document.getElementById('newAppointmentStoreSelect');
            const filterSelect = document.getElementById('filterStoreSelect');
            if (storeSelect && filterSelect && filterSelect.value) {
                storeSelect.value = filterSelect.value;
                console.log('Modal分店已設定為:', filterSelect.value);
            } else if (storeSelect && storeSelect.options.length > 1) {
                // 如果filterSelect没有值，但storeSelect有选项，使用第一个选项
                storeSelect.value = storeSelect.options[1].value; // 跳过"请选择分店"选项
                console.log('Modal分店已設定為預設值:', storeSelect.value);
            }
            
            // Modal開啟後初始化多服务功能
            console.log('準備初始化多服务功能');
            setTimeout(() => {
                console.log('執行多服务功能初始化');
                initMultiService();
                // 重置服务表单，但保持计数器为1（因为第一行已经存在）
                resetServicesFormKeepCounter();

            }, 100);
        }
    } else {
        console.log('找不到新增預約Modal元素');
    }
    
    // 新增時段Modal開啟時設定預設值
    const addTimeSlotModal = document.getElementById('addTimeSlotModal');
    if (addTimeSlotModal) {
        addTimeSlotModal.addEventListener('show.bs.modal', function() {
            // 取得當前篩選的分店
            const filterSelect = document.getElementById('filterStoreSelect');
            const timeSlotStoreSelect = document.getElementById('addTimeSlotStoreSelect');
            const roomCountInput = document.querySelector('#newTimeSlotForm input[name="room_count"]');
            const maxAppointmentsInput = document.querySelector('#newTimeSlotForm input[name="max_appointments"]');
            
            if (filterSelect && timeSlotStoreSelect) {
                // 載入分店資料到時段Modal
                fetch('/api/stores')
                    .then(res => res.json())
                    .then(res => {
                        timeSlotStoreSelect.innerHTML = '';
                        if (res.success && res.data && res.data.length) {
                            res.data.forEach(function(store) {
                                timeSlotStoreSelect.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                            });
                            
                            // 設定為當前篩選的分店
                            if (filterSelect.value) {
                                timeSlotStoreSelect.value = filterSelect.value;
                                // 禁用分店選擇
                                timeSlotStoreSelect.disabled = true;
                                console.log('時段Modal分店已設定為:', filterSelect.value, '並已禁用');
                                
                                // 載入該分店的房間數量
                                loadRoomCountForStore(filterSelect.value, roomCountInput, maxAppointmentsInput);
                            }
                        }
                    });
            }
        });
    }
    
    // 載入指定分店的房間數量
    function loadRoomCountForStore(storeId, roomCountInput, maxAppointmentsInput) {
        if (!storeId) {
            console.log('loadRoomCountForStore: 沒有提供storeId');
                return;
        }
        
        console.log('loadRoomCountForStore: 開始載入分店', storeId, '的房間資料');
        console.log('loadRoomCountForStore: roomCountInput元素:', roomCountInput);
        console.log('loadRoomCountForStore: maxAppointmentsInput元素:', maxAppointmentsInput);
        
                fetch(`/api/rooms?store_id=${storeId}`)
            .then(res => res.json())
            .then(res => {
                console.log('loadRoomCountForStore: API回應:', res);
                if (res.success && res.data) {
                    const roomCount = res.data.length;
                    console.log('分店', storeId, '的房間數量:', roomCount);
                    console.log('房間資料:', res.data);
                    
                    // 設定房間數目
                    if (roomCountInput) {
                                roomCountInput.value = roomCount;
                        console.log('已設定房間數目為:', roomCount);
                    } else {
                        console.log('找不到房間數目輸入欄位');
                    }
                    
                    // 設定預約上限為房間數目
                    if (maxAppointmentsInput) {
                        maxAppointmentsInput.value = roomCount;
                        console.log('已設定預約上限為:', roomCount);
                    } else {
                        console.log('找不到預約上限輸入欄位');
                    }
                } else {
                    console.log('無法載入房間資料，API回應:', res);
                    if (roomCountInput) roomCountInput.value = 1;
                    if (maxAppointmentsInput) maxAppointmentsInput.value = 1;
                }
            })
            .catch(err => {
                console.error('載入房間資料失敗:', err);
                if (roomCountInput) roomCountInput.value = 1;
                if (maxAppointmentsInput) maxAppointmentsInput.value = 1;
            });
    }
    
    // 新增時段Modal關閉時重新啟用分店選擇
    if (addTimeSlotModal) {
        addTimeSlotModal.addEventListener('hidden.bs.modal', function() {
            const timeSlotStoreSelect = document.getElementById('addTimeSlotStoreSelect');
            if (timeSlotStoreSelect) {
                timeSlotStoreSelect.disabled = false;
            }
        });
    }
    
    // 編輯時段Modal關閉時重新啟用分店選擇
    const editTimeSlotModal = document.getElementById('editTimeSlotModal');
    if (editTimeSlotModal) {
        editTimeSlotModal.addEventListener('hidden.bs.modal', function() {
            const editTimeSlotStore = document.getElementById('editTimeSlotStore');
            if (editTimeSlotStore) {
                editTimeSlotStore.disabled = false;
            }
        });
    }
    
    // 新增時段按鈕事件
    const addTimeSlotBtn = document.getElementById('addTimeSlotBtn');
    if (addTimeSlotBtn) {
        addTimeSlotBtn.addEventListener('click', function() {
            const form = document.getElementById('newTimeSlotForm');
            if (form && form.checkValidity()) {
                const formData = new FormData(form);
                const data = {};
                formData.forEach((value, key) => {
                    data[key] = value;
                });
                // 確保被禁用的分店選擇值也會提交
                const storeSelectEl = document.getElementById('editTimeSlotStore');
                if (storeSelectEl) {
                    data.store_id = storeSelectEl.value;
                }
                // 轉型數值欄位
                if (typeof data.room_count !== 'undefined') data.room_count = Number(data.room_count);
                if (typeof data.max_appointments !== 'undefined') data.max_appointments = Number(data.max_appointments);
                
                // 確保分店ID被包含（即使欄位被禁用）
                const filterSelect = document.getElementById('filterStoreSelect');
                if (filterSelect && filterSelect.value) {
                    data.store_id = filterSelect.value;
                }
                
                console.log('新增時段資料:', data);
                
                fetch('/api/time_slots', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify(data)
                })
        .then(res => res.json())
        .then(res => {
                    if (res.success) {
                        form.reset();
                        alert('已新增預約時段');
                        bootstrap.Modal.getInstance(document.getElementById('addTimeSlotModal')).hide();
                        // 重新載入時段資料
                        var periodFilter = document.getElementById('timeSlotPeriodFilter');
                        generateTimeSlots(periodFilter ? periodFilter.value : undefined, currentDate);
            } else {
                        alert('新增失敗: ' + (res.error || '未知錯誤'));
                    }
                })
                .catch(err => {
                    console.error('新增時段錯誤:', err);
                    alert('新增失敗: ' + err.message);
                });
            } else {
                form.reportValidity();
            }
        });
    }
    
    // 篩選按鈕事件
    var searchBtn = document.getElementById('searchBtn');
    if (searchBtn) {
        searchBtn.addEventListener('click', function() {
            var storeId = document.getElementById('filterStoreSelect') ? document.getElementById('filterStoreSelect').value : '';
            var period = document.getElementById('timeSlotPeriodFilter') ? document.getElementById('timeSlotPeriodFilter').value : '';
            loadAppointmentsForDate(currentDate);
            generateTimeSlots(period, currentDate);
        });
    }
    
    // 分店篩選自動觸發
    var filterSelect = document.getElementById('filterStoreSelect');
    if (filterSelect) {
        filterSelect.addEventListener('change', function() {
            var storeId = this.value;
            var periodFilter = document.getElementById('timeSlotPeriodFilter');
            var period = periodFilter ? periodFilter.value : '';
            loadAppointmentsForDate(currentDate);
            generateTimeSlots(period, currentDate);
        });
    }
    
    // 時段篩選自動觸發
var periodFilter = document.getElementById('timeSlotPeriodFilter');
    if (periodFilter) {
        periodFilter.addEventListener('change', function() {
            var period = this.value;
    var filterSelect = document.getElementById('filterStoreSelect');
    var storeId = filterSelect ? filterSelect.value : '';
            loadAppointmentsForDate(currentDate);
            generateTimeSlots(period, currentDate);
        });
    }
    
    // 重置按鈕事件
    var resetBtn = document.getElementById('resetBtn');
    if (resetBtn) {
        resetBtn.addEventListener('click', function() {
            var filterSelect = document.getElementById('filterStoreSelect');
            var periodFilter = document.getElementById('timeSlotPeriodFilter');
            
            if (periodFilter) {
                periodFilter.value = '';
            }
            
            if (filterSelect && filterSelect.options.length > 0) {
                filterSelect.value = filterSelect.options[0].value;
            }
            
            var storeId = filterSelect ? filterSelect.value : '';
            var period = periodFilter ? periodFilter.value : '';
            loadAppointmentsForDate(currentDate);
            generateTimeSlots(period, currentDate);
        });
    }
    
    // 新增預約按鈕事件
    const addAppointmentSaveBtn = document.getElementById('addAppointmentSaveBtn');
    if (addAppointmentSaveBtn) {
        addAppointmentSaveBtn.addEventListener('click', function() {
            console.log('🔵 新增預約按鈕被點擊');
            const form = document.getElementById('newAppointmentForm');
            if (!form) {
                console.error('❌ 找不到預約表單');
                return;
            }
            
            console.log('🔍 檢查表單驗證...');
            const isValid = form.checkValidity();
            console.log('🔍 表單驗證結果:', isValid);
            
            if (isValid) {
                console.log('✅ 表單驗證通過，開始提交...');
                const formData = new FormData(form);
                const data = {};
                formData.forEach((value, key) => {
                    data[key] = value;
                });
                
                // 手动添加禁用的表单元素值
                const disabledElements = form.querySelectorAll('select:disabled, input:disabled');
                disabledElements.forEach(element => {
                    if (element.name && element.value) {
                        data[element.name] = element.value;
                        console.log(`添加禁用的${element.name}: ${element.value}`);
                    }
                });
                
                // 确保store_id有值
                if (!data.store_id) {
                    const storeSelect = document.getElementById('newAppointmentStoreSelect');
                    const filterSelect = document.getElementById('filterStoreSelect');
                    if (storeSelect && storeSelect.value) {
                        data.store_id = storeSelect.value;
                    } else if (filterSelect && filterSelect.value) {
                        data.store_id = filterSelect.value;
                    } else if (storeSelect && storeSelect.options.length > 1) {
                        data.store_id = storeSelect.options[1].value;
                    }
                    console.log('自動設定store_id為:', data.store_id);
                }
                
                // 如果分店选择器被禁用，强制从选择器获取值
                const storeSelect = document.getElementById('newAppointmentStoreSelect');
                if (storeSelect && storeSelect.disabled && storeSelect.value) {
                    data.store_id = storeSelect.value;
                    console.log('從禁用的分店選擇器獲取store_id:', data.store_id);
                }
                
                // 收集多服务数据
                const services = collectServicesData();
                if (services.length > 0) {
                    data.services = services;
                    console.log('多服务数据:', services);
                }
                
                // ✅ 收集多个负责员工数据
                if (typeof collectStaffDataForAppointment === 'function') {
                    const staffData = collectStaffDataForAppointment();
                    if (staffData.staff_ids && staffData.staff_ids.length > 0) {
                        data.staff_ids = staffData.staff_ids;
                        data.staff_names = staffData.staff_names;
                        console.log('✅ 添加负责员工信息（多選）:', staffData);
                    }
                }
                
                console.log('📤 新增預約資料:', data);
                console.log('📤 會員編號:', data.member_id || '(無)');
                console.log('📤 電話:', data.phone || '(無)');
                console.log('📤 客戶姓名:', data.customer_name || '(無)');
                
                fetch('/api/appointments', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify(data)
                })
                .then(res => res.json())
                .then(res => {
                    console.log('📥 API 響應:', res);
                    console.log('📥 會員編號:', res.member_id || '(無)');
                    console.log('📥 自動創建會員:', res.auto_created_member || false);
                    // 直接處理成功響應（後端已自動創建會員，無需詢問）
                    if (res.success) {
                        handleAppointmentSuccess(res, form);
                    } else {
                        alert('創建預約失敗：' + (res.error || '未知錯誤'));
                    }
                })
                .catch(error => {
                    console.error('❌ 創建預約失敗:', error);
                    alert('創建預約失敗：' + error.message);
                });
            } else {
                console.warn('⚠️ 表單驗證失敗，請檢查必填欄位');
                form.reportValidity();
            }
        });
    }
    
    // 完整清空預約表單的函數
    function clearAppointmentForm() {
        console.log('開始清空預約表單...');
        const form = document.getElementById('newAppointmentForm');
        if (!form) {
            console.warn('找不到newAppointmentForm表單');
            return;
        }
        
        // 1. 重置表單
        form.reset();
        
        // 2. 手動清空所有輸入欄位（因為有些欄位是通過JavaScript設置的，reset可能無法清空）
        const fieldsToClear = [
            'appointmentCustomerName',
            'appointmentMemberId',
            'appointmentPhone',
            'appointmentIdNumber',
            'appointmentBirthday',
            'referrerNameInput',
            'newNotes'
        ];
        
        fieldsToClear.forEach(fieldId => {
            const field = document.getElementById(fieldId);
            if (field) {
                field.value = '';
                // 觸發input事件確保相關邏輯被重置
                field.dispatchEvent(new Event('input', { bubbles: true }));
                console.log(`已清空欄位: ${fieldId}`);
            }
        });
        
        // 3. 清空所有表單中的輸入框（更徹底的方式）
        const allTextInputs = form.querySelectorAll('input[type="text"], input[type="number"], input[type="date"], textarea');
        allTextInputs.forEach(input => {
            // 跳過預約時間、預約日期、分店等會在Modal打開時自動設定的欄位
            const name = input.name || '';
            const id = input.id || '';
            if (!name.includes('appointment_time') && 
                !name.includes('appointment_date') && 
                !name.includes('store_id') &&
                !name.includes('service_') &&
                !id.includes('registerDateInput')) {
                input.value = '';
            }
        });
        
        // 4. 清空證件類別選擇（恢復預設值為香港身份證）
        const idTypeSelect = document.getElementById('appointmentIdType');
        if (idTypeSelect) {
            idTypeSelect.value = '香港身份證';
            idTypeSelect.dispatchEvent(new Event('change', { bubbles: true }));
        }
        
        // 5. 清空性別選擇
        const genderSelect = document.getElementById('genderSelect');
        if (genderSelect) {
            genderSelect.value = '';
            genderSelect.dispatchEvent(new Event('change', { bubbles: true }));
        }
        
        // 6. 清空預約類別選擇（恢復預設值）
        const categorySelect = document.getElementById('appointmentCategory');
        if (categorySelect) {
            categorySelect.value = '報告';
        }
        
        // 7. 隱藏所有搜尋結果並清空內容
        const searchResults = [
            'appointmentNameZhSearchResult',
            'appointmentMemberIdSearchResult',
            'appointmentPhoneSearchResult',
            'appointmentIdNumberSearchResult',
            'referrerNameSearchResult'
        ];
        searchResults.forEach(resultId => {
            const result = document.getElementById(resultId);
            if (result) {
                result.style.display = 'none';
                result.innerHTML = '';
            }
        });
        
        // 8. 清空使用他人套票的資料
        if (typeof selectedOthersPackagesInAppointment !== 'undefined') {
            selectedOthersPackagesInAppointment = [];
            console.log('已清空使用他人套票資料');
        }
        
        // 更新套票顯示
        if (typeof updateAppointmentSelectedPackagesDisplay === 'function') {
            updateAppointmentSelectedPackagesDisplay();
        }
        
        // 9. 重置服務表單
        if (typeof resetServicesFormKeepCounter === 'function') {
            resetServicesFormKeepCounter();
        }
        
        // 10. 清空負責員工（顧問）
        const staffContainer = document.getElementById('appointmentStaffContainer');
        if (staffContainer) {
            console.log('開始清空顧問資料...');
            
            // 清空所有搜索输入框
            const allStaffSearchInputs = staffContainer.querySelectorAll('.appointment-staff-search');
            allStaffSearchInputs.forEach(input => {
                input.value = '';
                console.log('已清空顧問搜索輸入框:', input.getAttribute('data-index'));
            });
            
            // 清空所有隱藏字段（staff_ids 和 staff_names）
            const allStaffIdInputs = staffContainer.querySelectorAll('.appointment-staff-id');
            const allStaffNameInputs = staffContainer.querySelectorAll('.appointment-staff-name');
            allStaffIdInputs.forEach(input => {
                input.value = '';
                console.log('已清空顧問ID隱藏字段:', input.getAttribute('data-index'));
            });
            allStaffNameInputs.forEach(input => {
                input.value = '';
                console.log('已清空顧問名稱隱藏字段:', input.getAttribute('data-index'));
            });
            
            // 清空所有搜索结果容器
            const allResultContainers = staffContainer.querySelectorAll('.appointment-staff-search-result');
            allResultContainers.forEach(container => {
                container.style.display = 'none';
                container.innerHTML = '';
                console.log('已清空顧問搜索結果容器:', container.getAttribute('data-index'));
            });
            
            // 保留第一個員工行，但確保其內容已清空
            const firstStaffRow = staffContainer.querySelector('[data-staff-index="0"]');
            if (firstStaffRow) {
                const firstSearchInput = firstStaffRow.querySelector('.appointment-staff-search');
                const firstResultContainer = firstStaffRow.querySelector('.appointment-staff-search-result');
                if (firstSearchInput) firstSearchInput.value = '';
                if (firstResultContainer) {
                    firstResultContainer.style.display = 'none';
                    firstResultContainer.innerHTML = '';
                }
            }
            
            // 移除其他員工行（除了第一個）
            const otherStaffRows = staffContainer.querySelectorAll('[data-staff-index]:not([data-staff-index="0"])');
            otherStaffRows.forEach(row => {
                const index = row.getAttribute('data-staff-index');
                const resultContainer = staffContainer.querySelector(`.appointment-staff-search-result[data-index="${index}"]`);
                const hiddenIdInput = staffContainer.querySelector(`.appointment-staff-id[data-index="${index}"]`);
                const hiddenNameInput = staffContainer.querySelector(`.appointment-staff-name[data-index="${index}"]`);
                row.remove();
                if (resultContainer) resultContainer.remove();
                if (hiddenIdInput) hiddenIdInput.remove();
                if (hiddenNameInput) hiddenNameInput.remove();
                console.log('已移除顧問行:', index);
            });
            
            // 確保第一個員工行的隱藏字段也被清空
            const firstHiddenIdInput = staffContainer.querySelector('.appointment-staff-id[data-index="0"]');
            const firstHiddenNameInput = staffContainer.querySelector('.appointment-staff-name[data-index="0"]');
            if (firstHiddenIdInput) firstHiddenIdInput.value = '';
            if (firstHiddenNameInput) firstHiddenNameInput.value = '';
            
            console.log('✅ 顧問資料已完全清空');
        }
        
        // 11. 清空所有隱藏字段（如服務ID、員工ID等）
        const allHiddenInputs = form.querySelectorAll('input[type="hidden"]');
        allHiddenInputs.forEach(input => {
            const name = input.name || '';
            // 只清空非系統字段（保留必要的系統字段）
            if (!name.includes('csrf') && !name.includes('_token')) {
                input.value = '';
            }
        });
        
        // 12. 清空訂金相關欄位
        const depositFields = form.querySelectorAll('input[name="deposit_date"], input[name="deposit_amount"], input[name="collection_amount"], input[name="balance"]');
        depositFields.forEach(field => {
            if (field) field.value = '';
        });
        
        console.log('✅ 預約表單已完全清空');
    }
    
    // 處理預約成功的函數
    function handleAppointmentSuccess(res, form) {
        // 完整清空表單
        clearAppointmentForm();
        
        // 先关闭模态框
        const modal = bootstrap.Modal.getInstance(document.getElementById('newAppointmentModal'));
        if (modal) {
            modal.hide();
        }
        
        // 显示成功消息
        if (res.member_id) {
            if (res.auto_created_member) {
                alert(`已新增預約！\n\n✅ 系統已自動為客戶創建會員記錄\n會員編號：${res.member_id}`);
            } else {
                alert(`已新增預約！\n\n會員編號：${res.member_id}\n\n客戶為現有會員。`);
            }
        } else {
            // 預約創建成功，但沒有關聯會員（這是正常的，因為已移除自動創建會員功能）
            alert(`已新增預約！\n\n預約已成功創建，但未關聯會員。如需關聯會員，請在會員管理中手動添加會員編號。`);
        }
        
        // 延迟刷新时段数据，确保数据库事务已提交
        setTimeout(() => {
            console.log('刷新時段資料以更新可預約數量...');
            var periodFilter = document.getElementById('timeSlotPeriodFilter');
            // 确保使用当前选择的日期
            const dateToUse = currentDate || new Date();
            generateTimeSlots(periodFilter ? periodFilter.value : undefined, dateToUse);
            // 同时刷新预约列表
            if (typeof loadAppointmentsForDate === 'function') {
                loadAppointmentsForDate(dateToUse);
            }
        }, 200); // 延迟200ms确保数据库已提交
    }
    
    // 編輯時段按鈕事件
    const saveEditTimeSlotBtn = document.getElementById('saveEditTimeSlotBtn');
    if (saveEditTimeSlotBtn) {
        saveEditTimeSlotBtn.addEventListener('click', function() {
            const form = document.getElementById('editTimeSlotForm');
            if (form && form.checkValidity()) {
                const formData = new FormData(form);
                const data = {};
                formData.forEach((value, key) => {
                    data[key] = value;
                });
                // 確保被禁用的分店選擇值也會提交
                // 方法1: 從隱藏字段獲取
                const hiddenStoreId = document.getElementById('editTimeSlotStoreIdHidden');
                if (hiddenStoreId && hiddenStoreId.value) {
                    data.store_id = hiddenStoreId.value;
                    console.log('從隱藏字段獲取 store_id:', data.store_id);
                } else {
                    // 方法2: 從禁用下拉框獲取（備用）
                    const storeSelectEl = document.getElementById('editTimeSlotStore');
                    if (storeSelectEl && storeSelectEl.value) {
                        data.store_id = storeSelectEl.value;
                        console.log('從下拉框獲取 store_id:', data.store_id);
                    }
                }
                
                // 轉型數值欄位
                if (typeof data.room_count !== 'undefined') data.room_count = Number(data.room_count);
                if (typeof data.max_appointments !== 'undefined') data.max_appointments = Number(data.max_appointments);
                if (typeof data.store_id !== 'undefined' && data.store_id !== '') {
                    data.store_id = Number(data.store_id);
                }
                
                const timeSlotId = data.id;
                console.log('編輯時段資料:', data);
                
                fetch(`/api/time_slots/${timeSlotId}`, {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify(data)
                })
                .then(res => res.json())
                .then(res => {
                    if (res.success) {
                        alert('已更新預約時段');
                        bootstrap.Modal.getInstance(document.getElementById('editTimeSlotModal')).hide();
                        // 重新載入時段資料
                        var periodFilter = document.getElementById('timeSlotPeriodFilter');
                        generateTimeSlots(periodFilter ? periodFilter.value : undefined, currentDate);
                    } else {
                        alert('更新失敗: ' + (res.error || '未知錯誤'));
                    }
                })
                .catch(err => {
                    console.error('更新時段錯誤:', err);
                    alert('更新失敗: ' + err.message);
                });
            } else {
                form.reportValidity();
            }
        });
    }
});

// 打印標籤
function printLabel() {
    console.log('Printing label...');
    
    // 收集表單數據
    const formData = collectFormData();
    
    // 驗證必填字段
    if (!validateFormData(formData)) {
        return;
    }
    
    // 先創建打印記錄，然後顯示打印預覽
    createPrintRecord(formData).then((result) => {
        // 新增：會員資料更新提示
        if (result.member_updated && result.member_id) {
            alert(`會員編號：${result.member_id}\n系統已更新會員記錄`);
        }
        // 使用真實的記錄ID更新表單數據
        formData.record_id = result.record_id;
        // 顯示打印預覽
        showPrintPreview(formData);
    }).catch(error => {
        console.error('創建打印記錄失敗:', error);
        alert('創建打印記錄失敗，請稍後重試');
    });
}

// 多服务功能
let serviceRowCounter = 0;

// 初始化多服务功能
function initMultiService() {
    console.log('执行多服务功能初始化');
    
    // 绑定新增服务按钮
    const addServiceBtn = document.getElementById('addServiceBtn');
    if (addServiceBtn) {
        addServiceBtn.addEventListener('click', addServiceRow);
    }
    
    // 绑定服务搜索功能
    bindServiceSearchEvents();
    
    // 初始化第一个服务行的搜索功能
    console.log('初始化第一行搜索功能');
    bindServiceSearchForRow(0);
    
    // 为第一行的移除按钮添加事件处理（虽然默认隐藏）
    const firstRowRemoveBtn = document.querySelector('#serviceRow0 .remove-service');
    if (firstRowRemoveBtn) {
        firstRowRemoveBtn.addEventListener('click', function() {
            const firstRow = document.getElementById('serviceRow0');
            if (firstRow) {
                // 清空第一行的值而不是删除
                firstRow.querySelector('.service-search').value = '';
                firstRow.querySelector('.service-name').value = '';
                firstRow.querySelector('.service-price').value = '';
                firstRow.querySelector('.service-id').value = '';
            }
        });
    }
    

}

// 添加新的服务行
function addServiceRow() {
    const container = document.getElementById('servicesContainer');
    const newRow = document.createElement('div');
    newRow.className = 'row g-2 mb-2';
    newRow.id = `serviceRow${serviceRowCounter}`;
    
    console.log(`添加服务行，行号: ${serviceRowCounter}`);
    
    newRow.innerHTML = `
        <div class="col-md-4 position-relative">
            <div class="input-group">
                <input
                    type="text"
                    class="form-control service-search"
                    name="service_search_${serviceRowCounter}"
                    placeholder="請輸入服務編號或名稱搜尋"
                    autocomplete="off"
                    data-row="${serviceRowCounter}"
                />
                <button
                    class="btn btn-outline-secondary service-search-btn"
                    type="button"
                    data-row="${serviceRowCounter}"
                >
                    搜尋
                </button>
            </div>
            <div
                class="list-group position-absolute w-100 member-search-result service-search-result"
                style="
                    z-index: 9999;
                    display: none;
                    max-width: 320px;
                    top: 100%;
                    left: 0;
                "
                data-row="${serviceRowCounter}"
            ></div>
        </div>
        <div class="col-md-3">
            <input
                type="text"
                class="form-control service-name"
                name="service_name_${serviceRowCounter}"
                placeholder="服務名稱"
                readonly
            />
        </div>
        <div class="col-md-2">
            <input
                type="number"
                class="form-control service-price"
                name="service_price_${serviceRowCounter}"
                placeholder="價格"
                min="0"
                step="0.01"
            />
        </div>
        <div class="col-md-2">
            <input
                type="hidden"
                class="service-id"
                name="service_id_${serviceRowCounter}"
            />
            <button
                type="button"
                class="btn btn-outline-danger btn-sm remove-service"
                data-row="${serviceRowCounter}"
            >
                <i class="bi bi-trash"></i> 移除
            </button>
        </div>
    `;
    
    container.appendChild(newRow);
    
    // 绑定新行的搜索功能
    bindServiceSearchForRow(serviceRowCounter);
    
    // 绑定移除按钮
    const removeBtn = newRow.querySelector('.remove-service');
    removeBtn.addEventListener('click', function() {
        newRow.remove();
    });
    
    serviceRowCounter++;
    

}

// 绑定服务搜索事件
function bindServiceSearchEvents() {
    // 委托事件监听
    document.addEventListener('click', function(e) {
        if (e.target.classList.contains('service-search-btn')) {
            const row = e.target.getAttribute('data-row');
            console.log('搜索按钮点击，行号:', row);
            
            // 查找对应的搜索输入框和结果容器
            const searchInput = document.querySelector(`input[data-row="${row}"].service-search`);
            const searchResult = document.querySelector(`.service-search-result[data-row="${row}"]`);
            
            console.log('找到的元素:', {
                searchInput: !!searchInput,
                searchResult: !!searchResult,
                searchValue: searchInput ? searchInput.value : 'null'
            });
            
            if (searchInput && searchResult) {
                performServiceSearch(searchInput.value, searchResult, row);
            } else {
                console.error('未找到搜索输入框或结果容器');
            }
        }
        
        // 点击外部隐藏所有搜索结果
        if (!e.target.classList.contains('service-search') && 
            !e.target.classList.contains('service-search-btn') && 
            !e.target.closest('.service-search-result')) {
            const allResults = document.querySelectorAll('.service-search-result');
            allResults.forEach(result => {
                result.style.display = 'none';
            });
        }
    });
    
    // 搜索输入框事件
    document.addEventListener('input', function(e) {
        if (e.target.classList.contains('service-search')) {
            const row = e.target.getAttribute('data-row');
            const searchResult = document.querySelector(`.service-search-result[data-row="${row}"]`);
            
            console.log('输入框输入，行号:', row, '值:', e.target.value);
            
            // 防止重复搜索
            if (e.target._lastSearchValue === e.target.value) {
                return;
            }
            e.target._lastSearchValue = e.target.value;
            
            if (e.target.value.length >= 1) {
                performServiceSearch(e.target.value, searchResult, row);
            } else {
                searchResult.style.display = 'none';
            }
        }
    });
}

// 为特定行绑定服务搜索功能
function bindServiceSearchForRow(row) {
    const searchInput = document.querySelector(`input[data-row="${row}"].service-search`);
    const searchResult = document.querySelector(`.service-search-result[data-row="${row}"]`);
    
    console.log(`绑定行 ${row} 的搜索功能:`, {
        searchInput: !!searchInput,
        searchResult: !!searchResult
    });
    
    if (searchInput && searchResult) {
        // 移除之前的事件监听器（如果有的话）
        searchInput.removeEventListener('focus', searchInput._focusHandler);
        
        // 创建新的事件处理器
        searchInput._focusHandler = function() {
            console.log(`行 ${row} 输入框获得焦点，值:`, this.value);
            if (this.value.length >= 1) {
                performServiceSearch(this.value, searchResult, row);
            }
        };
        
        // 为这个特定的搜索输入框添加焦点事件
        searchInput.addEventListener('focus', searchInput._focusHandler);
    }
}

// 执行服务搜索
function performServiceSearch(keyword, resultContainer, row) {
    if (!keyword.trim()) {
        resultContainer.style.display = 'none';
        return;
    }
    
    console.log(`搜索服务: "${keyword}", 行: ${row}`);
    
    fetch(`/api/services?search=${encodeURIComponent(keyword)}`)
        .then(res => res.json())
        .then(res => {
            console.log('服务搜索响应:', res);
            if (res.success && res.data && res.data.length > 0) {
                resultContainer.innerHTML = '';
                res.data.forEach(service => {
                    const item = document.createElement('a');
                    item.href = '#';
                    item.className = 'list-group-item list-group-item-action';
                    // 使用正确的字段名：service_id, service_name, price
                    item.textContent = `${service.service_id} - ${service.service_name} ($${service.price})`;
                    
                    // 使用立即执行函数来确保row参数正确传递
                    (function(currentService, currentRow) {
                        item.addEventListener('click', function(e) {
                            e.preventDefault();
                            e.stopPropagation();
                            console.log('=== 点击服务事件开始 ===');
                            console.log('点击服务:', currentService);
                            console.log('当前行号:', currentRow);
                            console.log('结果容器:', resultContainer);
                            
                            // 立即隐藏搜索结果
                            resultContainer.style.display = 'none';
                            
                            // 直接设置值
                            console.log('开始直接设置值...');
                            console.log('service对象:', currentService);
                            console.log('row值:', currentRow);
                            
                            try {
                                // 直接查找和设置输入框
                                const searchInput = document.querySelector(`input[data-row="${currentRow}"].service-search`);
                                const nameInput = document.querySelector(`input[name="service_name_${currentRow}"]`);
                                const priceInput = document.querySelector(`input[name="service_price_${currentRow}"]`);
                                const idInput = document.querySelector(`input[name="service_id_${currentRow}"]`);
                                
                                console.log('选择器:', {
                                    searchSelector: `input[data-row="${currentRow}"].service-search`,
                                    nameSelector: `input[name="service_name_${currentRow}"]`,
                                    priceSelector: `input[name="service_price_${currentRow}"]`,
                                    idSelector: `input[name="service_id_${currentRow}"]`
                                });
                                
                                console.log('找到的输入框:', {
                                    searchInput: !!searchInput,
                                    nameInput: !!nameInput,
                                    priceInput: !!priceInput,
                                    idInput: !!idInput
                                });
                                
                                // 验证找到的是正确的行
                                if (searchInput) {
                                    console.log('搜索输入框的data-row属性:', searchInput.getAttribute('data-row'));
                                    console.log('搜索输入框的name属性:', searchInput.getAttribute('name'));
                                }
                                
                                if (searchInput) {
                                    searchInput.value = `${currentService.service_id} - ${currentService.service_name}`;
                                    console.log('设置搜索输入框:', searchInput.value);
                                }
                                
                                if (nameInput) {
                                    nameInput.value = currentService.service_name;
                                    console.log('设置服务名称:', nameInput.value);
                                }
                                
                                if (priceInput) {
                                    priceInput.value = currentService.price;
                                    console.log('设置服务价格:', priceInput.value);
                                }
                                
                                if (idInput) {
                                    idInput.value = currentService.id;
                                    console.log('设置服务ID:', idInput.value);
                                }
                                
                                console.log('直接设置值完成');
                                console.log('=== 点击服务事件结束 ===');
                            } catch (error) {
                                console.error('直接设置值失败:', error);
                            }
                        });
                    })(service, row);
                    
                    resultContainer.appendChild(item);
                });
                resultContainer.style.display = 'block';
                console.log(`显示 ${res.data.length} 个服务选项`);
            } else {
                resultContainer.innerHTML = '<div class="list-group-item text-muted">沒有找到相關服務</div>';
                resultContainer.style.display = 'block';
                console.log('没有找到相关服务');
            }
        })
        .catch(err => {
            console.error('搜索服务失败:', err);
            resultContainer.innerHTML = '<div class="list-group-item text-danger">搜索失败</div>';
            resultContainer.style.display = 'block';
        });
}

// 选择服务
function selectService(service, row) {
    console.log('=== selectService函数开始执行 ===');
    console.log(`选择服务 - 行: ${row}, 服务:`, service);
    
    // 使用更具体的选择器
    const searchInput = document.querySelector(`input[data-row="${row}"].service-search`);
    const nameInput = document.querySelector(`input[name="service_name_${row}"]`);
    const priceInput = document.querySelector(`input[name="service_price_${row}"]`);
    const idInput = document.querySelector(`input[name="service_id_${row}"]`);
    
    console.log('选择器:', {
        searchSelector: `input[data-row="${row}"].service-search`,
        nameSelector: `input[name="service_name_${row}"]`,
        priceSelector: `input[name="service_price_${row}"]`,
        idSelector: `input[name="service_id_${row}"]`
    });
    
    console.log('找到的元素:', {
        searchInput: searchInput,
        nameInput: nameInput,
        priceInput: priceInput,
        idInput: idInput
    });
    
    // 尝试设置值并验证
    if (searchInput) {
        searchInput.value = `${service.service_id} - ${service.service_name}`;
        console.log('设置搜索输入框:', searchInput.value);
        console.log('验证搜索输入框值:', searchInput.value);
    } else {
        console.error('未找到搜索输入框');
    }
    
    if (nameInput) {
        nameInput.value = service.service_name;
        console.log('设置服务名称:', nameInput.value);
        console.log('验证服务名称值:', nameInput.value);
    } else {
        console.error('未找到服务名称输入框');
    }
    
    if (priceInput) {
        priceInput.value = service.price;
        console.log('设置服务价格:', priceInput.value);
        console.log('验证服务价格值:', priceInput.value);
        
        // 触发input事件以确保总价格更新
        const inputEvent = new Event('input', { bubbles: true });
        priceInput.dispatchEvent(inputEvent);
    } else {
        console.error('未找到服务价格输入框');
    }
    
    if (idInput) {
        idInput.value = service.id;
        console.log('设置服务ID:', idInput.value);
        console.log('验证服务ID值:', idInput.value);
    } else {
        console.error('未找到服务ID输入框');
    }
    
    // 使用setTimeout确保DOM更新
    setTimeout(() => {
        console.log('延迟验证 - 搜索输入框值:', searchInput ? searchInput.value : 'null');
        console.log('延迟验证 - 服务名称值:', nameInput ? nameInput.value : 'null');
        console.log('延迟验证 - 服务价格值:', priceInput ? priceInput.value : 'null');
        console.log('延迟验证 - 服务ID值:', idInput ? idInput.value : 'null');
        
        // 如果值没有设置成功，尝试使用不同的方法
        if (!nameInput || !nameInput.value) {
            console.log('尝试使用备用方法设置值...');
            const allNameInputs = document.querySelectorAll('input[name^="service_name_"]');
            const allPriceInputs = document.querySelectorAll('input[name^="service_price_"]');
            const allIdInputs = document.querySelectorAll('input[name^="service_id_"]');
            
            console.log('找到的所有输入框:', {
                nameInputs: allNameInputs.length,
                priceInputs: allPriceInputs.length,
                idInputs: allIdInputs.length
            });
            
            // 尝试设置第一个找到的输入框
            if (allNameInputs.length > 0) {
                allNameInputs[0].value = service.service_name;
                console.log('使用备用方法设置服务名称:', allNameInputs[0].value);
            }
            if (allPriceInputs.length > 0) {
                allPriceInputs[0].value = service.price;
                console.log('使用备用方法设置服务价格:', allPriceInputs[0].value);
            }
            if (allIdInputs.length > 0) {
                allIdInputs[0].value = service.id;
                console.log('使用备用方法设置服务ID:', allIdInputs[0].value);
            }
        }
    }, 100);
    

}



// 收集多服务数据
function collectServicesData() {
    const services = [];
    const serviceRows = document.querySelectorAll('[id^="serviceRow"]');
    
    serviceRows.forEach(row => {
        const rowNum = row.id.replace('serviceRow', '');
        const serviceId = document.querySelector(`input[name="service_id_${rowNum}"]`).value;
        const serviceName = document.querySelector(`input[name="service_name_${rowNum}"]`).value;
        const servicePrice = document.querySelector(`input[name="service_price_${rowNum}"]`).value;
        
        // ✅ 修改：只要有服務名稱就收集，支持套票（套票可能沒有 service_id）
        if (serviceName && serviceName.trim()) {
            services.push({
                service_id: serviceId || null,  // 套票可能沒有 service_id
                service_name: serviceName,
                service_price: parseFloat(servicePrice) || 0
            });
        }
    });
    
    return services;
}

// 重置多服务表单
function resetServicesForm() {
    const container = document.getElementById('servicesContainer');
    if (container) {
        // 保留第一行，删除其他行
        const rows = container.querySelectorAll('[id^="serviceRow"]');
        for (let i = 1; i < rows.length; i++) {
            rows[i].remove();
        }
        
        // 重置第一行
        const firstRow = document.getElementById('serviceRow0');
        if (firstRow) {
            firstRow.querySelector('.service-search').value = '';
            firstRow.querySelector('.service-name').value = '';
            firstRow.querySelector('.service-price').value = '';
            firstRow.querySelector('.service-id').value = '';
        }
        
        // 重置计数器
        serviceRowCounter = 0;
    }
}

// 重置多服务表单但保持计数器
function resetServicesFormKeepCounter() {
    const container = document.getElementById('servicesContainer');
    if (container) {
        // 保留第一行，删除其他行
        const rows = container.querySelectorAll('[id^="serviceRow"]');
        for (let i = 1; i < rows.length; i++) {
            rows[i].remove();
        }
        
        // 重置第一行
        const firstRow = document.getElementById('serviceRow0');
        if (firstRow) {
            firstRow.querySelector('.service-search').value = '';
            firstRow.querySelector('.service-name').value = '';
            firstRow.querySelector('.service-price').value = '';
            firstRow.querySelector('.service-id').value = '';
        }
        
        // 保持计数器为1（因为第一行已经存在，下一个新行应该是行号1）
        serviceRowCounter = 1;
    }
}

// 在页面加载完成后初始化多服务功能
document.addEventListener('DOMContentLoaded', function() {
    console.log('页面加载完成，开始初始化多服务功能');
    
    // 测试selectService函数是否可用
    console.log('测试selectService函数可用性:', typeof selectService);
    if (typeof selectService === 'function') {
        console.log('selectService函数可用');
    } else {
        console.error('selectService函数不可用');
    }
    
    // 测试选择器
    setTimeout(() => {
        console.log('=== 测试选择器 ===');
        const allSearchInputs = document.querySelectorAll('input[data-row]');
        console.log('所有带data-row的搜索输入框:', allSearchInputs.length);
        allSearchInputs.forEach((input, index) => {
            console.log(`输入框 ${index}:`, {
                dataRow: input.getAttribute('data-row'),
                name: input.getAttribute('name'),
                value: input.value
            });
        });
    }, 1000);
    
    initMultiService();
    // initOthersPackageInAppointment(); // ✅ 已移至 shared_appointment_modal.js 中的新实现
});

// 確保函數在全局作用域中可用
function importAppointments(event) {
    if (event) {
        event.preventDefault();
    }

    const fileInput = document.getElementById('appointmentImportFile');
    if (!fileInput || !fileInput.files || fileInput.files.length === 0) {
        alert('請選擇匯入檔案');
        return;
    }

    const file = fileInput.files[0];
    const allowedExt = ['.csv', '.xlsx', '.xls'];
    const lowerName = file.name.toLowerCase();
    if (!allowedExt.some(ext => lowerName.endsWith(ext))) {
        alert('請上傳 CSV 或 Excel (.xlsx) 檔案');
        return;
    }

    const formData = new FormData();
    formData.append('importFile', file);

    const importBtn = event ? event.target : null;
    let originalHtml = '';
    if (importBtn) {
        originalHtml = importBtn.innerHTML;
        importBtn.disabled = true;
        importBtn.innerHTML = '<i class="bi bi-hourglass-split"></i> 匯入中...';
    }

    fetch('/api/appointments/import', {
        method: 'POST',
        body: formData
    })
        .then(async (response) => {
            let data;
            try {
                data = await response.json();
            } catch (parseErr) {
                throw new Error('無法解析伺服器回應');
            }

            if (!response.ok) {
                throw new Error(data && data.error ? data.error : '匯入失敗，請稍後再試');
            }

            if (importBtn) {
                importBtn.disabled = false;
                importBtn.innerHTML = originalHtml;
            }

            const modalElement = document.getElementById('importAppointmentsModal');
            const modalInstance = bootstrap.Modal.getInstance(modalElement);
            if (modalInstance) {
                modalInstance.hide();
            }

            window.__lastImportedDates = Array.isArray(data.imported_dates) ? data.imported_dates : [];

            // 清空檔案選擇
            fileInput.value = '';

            showAppointmentImportResult(data);

            const importedDates = Array.isArray(data.imported_dates) ? data.imported_dates : [];

            if (importedDates.length > 0) {
                try {
                    const firstDateStr = importedDates[0];
                    if (firstDateStr) {
                        const parsedDate = new Date(firstDateStr);
                        if (!isNaN(parsedDate.getTime())) {
                            window.currentDate = parsedDate;
                            if (typeof refreshDateDisplay === 'function') {
                                refreshDateDisplay();
                            }
                        } else if (typeof refreshDateDisplay === 'function') {
                            refreshDateDisplay();
                        }
                    } else if (typeof refreshDateDisplay === 'function') {
                        refreshDateDisplay();
                    }
                } catch (dateErr) {
                    console.error('更新當前日期失敗:', dateErr);
                    if (typeof refreshDateDisplay === 'function') {
                        refreshDateDisplay();
                    }
                }
            } else if (typeof refreshDateDisplay === 'function') {
                refreshDateDisplay();
            }

            try {
                const periodFilter = document.getElementById('timeSlotPeriodFilter');
                const period = periodFilter ? periodFilter.value : '';
                if (typeof window.generateTimeSlots === 'function') {
                    window.generateTimeSlots(period, window.currentDate || new Date());
                }
            } catch (slotErr) {
                console.error('刷新時段資料失敗:', slotErr);
            }

            try {
                window.dispatchEvent(new CustomEvent('appointmentsImported', {
                    detail: { dates: importedDates }
                }));
            } catch (evtErr) {
                console.error('廣播匯入事件失敗:', evtErr);
            }

        try {
            window.location.href = '/appointment_records';
        } catch (navErr) {
            console.error('自動跳轉預約記錄頁失敗:', navErr);
        }
        })
        .catch((error) => {
            console.error('匯入預約失敗:', error);
            if (importBtn) {
                importBtn.disabled = false;
                importBtn.innerHTML = originalHtml;
            }
            alert(error.message || '匯入失敗，請檢查檔案格式或聯繫系統管理員');
        });
}

function showAppointmentImportResult(data) {
    const container = document.getElementById('appointmentImportResultContent');
    if (!container) {
        console.warn('找不到匯入結果容器');
        return;
    }

    if (data && data.success === false && data.error) {
        alert(data.error);
        return;
    }

    const successCount = data && typeof data.success_count === 'number' ? data.success_count : 0;
    const errorCount = data && typeof data.error_count === 'number' ? data.error_count : 0;
    const totalCount = data && typeof data.total_count === 'number' ? data.total_count : successCount + errorCount;

    let html = `
        <div class="row mb-3">
            <div class="col-md-4">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-success">${successCount}</h5>
                        <p class="card-text">成功匯入</p>
                    </div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-warning">${errorCount}</h5>
                        <p class="card-text">匯入失敗</p>
                    </div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-info">${totalCount}</h5>
                        <p class="card-text">總筆數</p>
                    </div>
                </div>
            </div>
        </div>
    `;

    if (data && Array.isArray(data.errors) && data.errors.length > 0) {
        const rows = data.errors.map((err) => `
            <tr>
                <td>${err.row || '-'}</td>
                <td>${(err.customer_name || '').toString().substring(0, 50)}</td>
                <td>${err.appointment_date || '-'}</td>
                <td>${err.error || '-'}</td>
            </tr>
        `).join('');

        html += `
            <div class="alert alert-warning">
                <h6><i class="bi bi-exclamation-triangle"></i> 匯入錯誤詳情</h6>
                <div class="table-responsive" style="max-height: 300px; overflow-y: auto;">
                    <table class="table table-sm">
                        <thead>
                            <tr>
                                <th>行號</th>
                                <th>姓名</th>
                                <th>預約日期</th>
                                <th>錯誤訊息</th>
                            </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
            </div>
        `;
    } else {
        html += `
            <div class="alert alert-success mb-0">
                <i class="bi bi-check-circle"></i> 所有資料皆匯入成功。
            </div>
        `;
    }

    container.innerHTML = html;

    const resultModalEl = document.getElementById('appointmentImportResultModal');
    if (resultModalEl) {
        const resultModal = bootstrap.Modal.getOrCreateInstance(resultModalEl);
        resultModal.show();
    }
}

window.importAppointments = importAppointments;
window.showAppointmentImportResult = showAppointmentImportResult;

/* ❌ 旧代码已废弃 - 此功能已移至 shared_appointment_modal.js
 * 原因：此处的实现引用了不存在的 DOM 元素，导致运行时错误
 * 新实现使用 HTML 模板中预定义的模态框和正确的元素 ID
 * 修复日期：2025-10-15
 */

/*
// 预约页面使用他人套票功能
let selectedOthersPackageInAppointment = null;

function initOthersPackageInAppointment() {
    const useBtn = document.getElementById('useOthersPackageInAppointmentBtn');
    const clearBtn = document.getElementById('clearOthersPackageInAppointmentBtn');
    
    if (useBtn) {
        useBtn.addEventListener('click', function() {
            // 检查是否已经有使用他人套票的弹窗存在
            if (!document.getElementById('useOthersPackageModalInAppointment')) {
                createOthersPackageModalInAppointment();
            }
            const modal = new bootstrap.Modal(document.getElementById('useOthersPackageModalInAppointment'));
            modal.show();
        });
    }
    
    if (clearBtn) {
        clearBtn.addEventListener('click', function() {
            selectedOthersPackageInAppointment = null;
            document.getElementById('selectedOthersPackageInAppointment').style.display = 'none';
        });
    }
}

function createOthersPackageModalInAppointment() {
    const modalHTML = `
        <div class="modal fade" id="useOthersPackageModalInAppointment" tabindex="-1">
          <div class="modal-dialog modal-lg">
            <div class="modal-content">
              <div class="modal-header">
                <h5 class="modal-title">使用他人套票</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
              </div>
              <div class="modal-body">
                <div class="row mb-3">
                  <div class="col-md-4">
                    <label class="form-label">會員編號</label>
                    <input type="text" class="form-control" id="othersPackageMemberIdInAppointment" placeholder="請輸入會員編號">
                  </div>
                  <div class="col-md-4">
                    <label class="form-label">電話</label>
                    <input type="text" class="form-control" id="othersPackagePhoneInAppointment" placeholder="請輸入電話">
                  </div>
                  <div class="col-md-4">
                    <label class="form-label">姓名</label>
                    <input type="text" class="form-control" id="othersPackageNameInAppointment" placeholder="請輸入姓名">
                  </div>
                </div>
                <div class="mb-3">
                  <button type="button" class="btn btn-primary" id="searchOthersPackageInAppointmentBtn">
                    <i class="bi bi-search"></i> 查詢套票
                  </button>
                </div>
                <div id="othersPackageListContainerInAppointment" style="display: none;">
                  <h6 class="fw-bold mb-2">可用套票列表</h6>
                  <div class="table-responsive">
                    <table class="table table-hover table-sm">
                      <thead>
                        <tr>
                          <th>會員編號</th>
                          <th>姓名</th>
                          <th>套票名稱</th>
                          <th>剩餘次數</th>
                          <th>到期日期</th>
                          <th>操作</th>
                        </tr>
                      </thead>
                      <tbody id="othersPackageListInAppointment">
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
    `;
    document.body.insertAdjacentHTML('beforeend', modalHTML);
    
    // 绑定搜索按钮事件
    document.getElementById('searchOthersPackageInAppointmentBtn').addEventListener('click', searchOthersPackagesInAppointment);
}

async function searchOthersPackagesInAppointment() {
    const memberId = document.getElementById('othersPackageMemberIdInAppointment').value.trim();
    const phone = document.getElementById('othersPackagePhoneInAppointment').value.trim();
    const name = document.getElementById('othersPackageNameInAppointment').value.trim();
    
    if (!memberId && !phone && !name) {
        alert('請至少輸入一個查詢條件');
        return;
    }
    
    try {
        const params = new URLSearchParams();
        if (memberId) params.append('member_id', memberId);
        if (phone) params.append('phone', phone);
        if (name) params.append('name', name);
        
        const response = await fetch(`/api/member_packages/search?${params.toString()}`);
        const data = await response.json();
        
        if (data.success) {
            displayOthersPackagesInAppointment(data.packages);
        } else {
            alert(data.message || '查詢套票失敗');
        }
    } catch (error) {
        console.error('查詢套票錯誤:', error);
        alert('查詢套票時發生錯誤');
    }
}

function displayOthersPackagesInAppointment(packages) {
    const listContainer = document.getElementById('othersPackageListContainerInAppointment');
    const list = document.getElementById('othersPackageListInAppointment');
    
    if (!packages || packages.length === 0) {
        list.innerHTML = '<tr><td colspan="6" class="text-center">未找到可用套票</td></tr>';
        listContainer.style.display = 'block';
        return;
    }
    
    list.innerHTML = packages.map(pkg => {
        // 转义字符串以避免JS注入和引号问题
        const escapedMemberId = (pkg.member_id || '').replace(/'/g, "\\'");
        const escapedMemberName = (pkg.member_name || '').replace(/'/g, "\\'");
        const escapedPackageName = (pkg.package_name || '').replace(/'/g, "\\'");
        
        return `
        <tr>
            <td>${pkg.member_id || '-'}</td>
            <td>${pkg.member_name || '-'}</td>
            <td>${pkg.package_name || '-'}</td>
            <td>${pkg.remaining_services || 0}</td>
            <td>${pkg.expiry_date || '無期限'}</td>
            <td>
                <button class="btn btn-sm btn-success" onclick="selectOthersPackageInAppointment(${pkg.id}, '${escapedMemberId}', '${escapedMemberName}', '${escapedPackageName}', ${pkg.remaining_services})">
                    使用
                </button>
            </td>
        </tr>
        `;
    }).join('');
    
    listContainer.style.display = 'block';
}

function selectOthersPackageInAppointment(packageId, memberId, memberName, packageName, remainingServices) {
    selectedOthersPackageInAppointment = {
        id: packageId,
        member_id: memberId,
        member_name: memberName,
        package_name: packageName,
        remaining_services: remainingServices
    };
    
    // 显示选中的套票信息
    const infoText = `${memberName} (${memberId}) - ${packageName} (剩餘 ${remainingServices} 次)`;
    document.getElementById('othersPackageInfoInAppointment').textContent = infoText;
    document.getElementById('selectedOthersPackageInAppointment').style.display = 'block';
    
    // 关闭弹窗
    const modal = bootstrap.Modal.getInstance(document.getElementById('useOthersPackageModalInAppointment'));
    if (modal) {
        modal.hide();
    }
}
*/ 