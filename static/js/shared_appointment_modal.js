// 共享的预约Modal JavaScript功能

// 載入分店資料到新增預約Modal
function loadStoresToModal() {
    console.log('載入分店資料到Modal');
    const modalStoreSelect = document.getElementById('newAppointmentStoreSelect');
    if (modalStoreSelect) {
        // 先获取用户权限，然后根据权限过滤分店
        Promise.all([
            fetch('/api/stores').then(res => res.json()),
            fetch('/api/my_permissions').then(res => res.json())
        ]).then(([storesRes, permissionsRes]) => {
            console.log('Modal分店資料:', storesRes);
            console.log('Modal權限資料:', permissionsRes);
            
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
                
                // 如果没有设置默认值，设置第一个选项
                if (!modalStoreSelect.value && availableStores.length > 0) {
                    modalStoreSelect.value = availableStores[0].id;
                    console.log('Modal分店已設定為預設值:', availableStores[0].store_name);
                }
            }
        }).catch(err => {
            console.error('載入分店資料失敗:', err);
            modalStoreSelect.innerHTML = '<option value="">載入失敗</option>';
        });
    }
}

// 初始化预约Modal
function initializeAppointmentModal() {
    console.log('初始化预约Modal');
    
    // 页面加载时先加载分店数据
    loadStoresToModal();
    initializeReferrerNameSearch();
    
    // 新增預約Modal開啟時設定預設值
    const newAppointmentModal = document.getElementById('newAppointmentModal');
    if (newAppointmentModal) {
        console.log('找到新增預約Modal元素，準備綁定事件');
        
        // 本地清空顧問字段的函數（確保一定能執行）
        function clearStaffFields() {
            console.log('🔧 開始清空顧問字段...');
            const staffContainer = document.getElementById('appointmentStaffContainer');
            if (!staffContainer) {
                console.warn('找不到appointmentStaffContainer');
                return;
            }
            
            // 清空所有搜索输入框
            const allStaffSearchInputs = staffContainer.querySelectorAll('.appointment-staff-search');
            allStaffSearchInputs.forEach(input => {
                const oldValue = input.value;
                input.value = '';
                if (oldValue) {
                    console.log('✅ 已清空顧問搜索輸入框:', input.getAttribute('data-index'), '原值:', oldValue);
                }
            });
            
            // 清空所有隱藏字段（staff_ids 和 staff_names）
            const allStaffIdInputs = staffContainer.querySelectorAll('.appointment-staff-id');
            const allStaffNameInputs = staffContainer.querySelectorAll('.appointment-staff-name');
            allStaffIdInputs.forEach(input => {
                const oldValue = input.value;
                input.value = '';
                if (oldValue) {
                    console.log('✅ 已清空顧問ID隱藏字段:', input.getAttribute('data-index'), '原值:', oldValue);
                }
            });
            allStaffNameInputs.forEach(input => {
                const oldValue = input.value;
                input.value = '';
                if (oldValue) {
                    console.log('✅ 已清空顧問名稱隱藏字段:', input.getAttribute('data-index'), '原值:', oldValue);
                }
            });
            
            // 清空所有搜索结果容器
            const allResultContainers = staffContainer.querySelectorAll('.appointment-staff-search-result');
            allResultContainers.forEach(container => {
                container.style.display = 'none';
                container.innerHTML = '';
            });
            
            console.log('✅ 顧問字段清空完成');
        }
        
        // Modal關閉時清空表單（確保下次打開時是乾淨的）
        newAppointmentModal.addEventListener('hidden.bs.modal', function() {
            console.log('Modal hidden.bs.modal 事件觸發 - 清空表單');
            // 清空顧問字段
            clearStaffFields();
            if (typeof clearAppointmentForm === 'function') {
                clearAppointmentForm();
            } else {
                // 手動清空
                const form = document.getElementById('newAppointmentForm');
                if (form) {
                    form.reset();
                    // 清空所有輸入欄位
                    const allInputs = form.querySelectorAll('input[type="text"], input[type="number"], input[type="date"], textarea');
                    allInputs.forEach(input => {
                        if (input.id !== 'registerDateInput') { // 保留登記日期預設值
                            input.value = '';
                        }
                    });
                    // 清空所有選擇框（除了預約類別和證件類別，它們有預設值）
                    const allSelects = form.querySelectorAll('select');
                    allSelects.forEach(select => {
                        if (select.id === 'appointmentCategory') {
                            select.value = '報告';
                        } else if (select.id === 'appointmentIdType') {
                            select.value = '香港身份證';  // 保持證件類別預設值
                        } else if (select.id !== 'newAppointmentStoreSelect') {
                            select.value = '';
                        }
                    });
                }
            }
            // 再次清空顧問字段（確保）
            setTimeout(() => {
                clearStaffFields();
            }, 100);
        });
        
        // 使用多種事件來確保能正確觸發
        newAppointmentModal.addEventListener('show.bs.modal', function() {
            console.log('Modal show.bs.modal 事件觸發');
            // 立即清空顧問字段
            clearStaffFields();
            // 在Modal顯示前先清空
            if (typeof clearAppointmentForm === 'function') {
                clearAppointmentForm();
            }
            setupModalDefaults();
        });
        
        newAppointmentModal.addEventListener('shown.bs.modal', function() {
            console.log('Modal shown.bs.modal 事件觸發');
            // 再次清空顧問字段
            clearStaffFields();
            // 再次確保清空（防止有殘留）
            if (typeof clearAppointmentForm === 'function') {
                clearAppointmentForm();
            }
            setupModalDefaults();
            // 延迟初始化介绍人搜索功能，确保Modal完全显示后元素可用
            setTimeout(() => {
                console.log('延迟初始化介绍人搜索功能');
                initializeReferrerNameSearch();
                // 再次清空顧問字段（確保DOM完全加載後）
                clearStaffFields();
            }, 200);
        });
        
        // 在Modal打开时也初始化（双重保障）
        newAppointmentModal.addEventListener('show.bs.modal', function() {
            console.log('Modal show.bs.modal 事件觸發 - 准备初始化介绍人搜索');
            setTimeout(() => {
                initializeReferrerNameSearch();
            }, 100);
        });
        
        // 本地清空顧問字段的函數（確保一定能執行）
        function clearStaffFields() {
            console.log('🔧 開始清空顧問字段...');
            const staffContainer = document.getElementById('appointmentStaffContainer');
            if (!staffContainer) {
                console.warn('找不到appointmentStaffContainer');
                return;
            }
            
            // 清空所有搜索输入框
            const allStaffSearchInputs = staffContainer.querySelectorAll('.appointment-staff-search');
            allStaffSearchInputs.forEach(input => {
                const oldValue = input.value;
                input.value = '';
                if (oldValue) {
                    console.log('✅ 已清空顧問搜索輸入框:', input.getAttribute('data-index'), '原值:', oldValue);
                }
            });
            
            // 清空所有隱藏字段（staff_ids 和 staff_names）
            const allStaffIdInputs = staffContainer.querySelectorAll('.appointment-staff-id');
            const allStaffNameInputs = staffContainer.querySelectorAll('.appointment-staff-name');
            allStaffIdInputs.forEach(input => {
                const oldValue = input.value;
                input.value = '';
                if (oldValue) {
                    console.log('✅ 已清空顧問ID隱藏字段:', input.getAttribute('data-index'), '原值:', oldValue);
                }
            });
            allStaffNameInputs.forEach(input => {
                const oldValue = input.value;
                input.value = '';
                if (oldValue) {
                    console.log('✅ 已清空顧問名稱隱藏字段:', input.getAttribute('data-index'), '原值:', oldValue);
                }
            });
            
            // 清空所有搜索结果容器
            const allResultContainers = staffContainer.querySelectorAll('.appointment-staff-search-result');
            allResultContainers.forEach(container => {
                container.style.display = 'none';
                container.innerHTML = '';
            });
            
            console.log('✅ 顧問字段清空完成');
        }
        
        function setupModalDefaults() {
            console.log('設定Modal預設值');
            
            // 先清空表單（確保沒有殘留資料）
            if (typeof clearAppointmentForm === 'function') {
                clearAppointmentForm();
            } else {
                // 如果clearAppointmentForm不存在，手動清空關鍵欄位
                const form = document.getElementById('newAppointmentForm');
                if (form) {
                    form.reset();
                    // 清空關鍵欄位
                    const keyFields = ['appointmentCustomerName', 'appointmentMemberId', 'appointmentPhone', 
                                     'appointmentIdNumber', 'appointmentBirthday', 'referrerNameInput', 'newNotes'];
                    keyFields.forEach(fieldId => {
                        const field = document.getElementById(fieldId);
                        if (field) field.value = '';
                    });
                    // 清空選擇框（證件類別恢復預設值為香港身份證）
                    const idTypeSelect = document.getElementById('appointmentIdType');
                    const genderSelect = document.getElementById('genderSelect');
                    if (idTypeSelect) idTypeSelect.value = '香港身份證';
                    if (genderSelect) genderSelect.value = '';
                }
            }
            
            
            // 設定預設日期
            const dateInput = document.querySelector('#newAppointmentForm input[name="appointment_date"]');
            if (dateInput) dateInput.value = getCurrentDateStr();
            
            // 設定證件類別預設值為香港身份證
            const idTypeSelect = document.getElementById('appointmentIdType');
            if (idTypeSelect) {
                idTypeSelect.value = '香港身份證';
                console.log('證件類別已設定為預設值: 香港身份證');
            }
            
            // 設定預設分店 - 确保分店选择器有值
            const storeSelect = document.getElementById('newAppointmentStoreSelect');
            const filterSelect = document.getElementById('filterStoreSelect');
            
            console.log('分店選擇器檢查:', {
                storeSelect: !!storeSelect,
                filterSelect: !!filterSelect,
                filterSelectValue: filterSelect ? filterSelect.value : 'null',
                storeSelectOptions: storeSelect ? storeSelect.options.length : 'null'
            });
            
            if (storeSelect && filterSelect && filterSelect.value) {
                storeSelect.value = filterSelect.value;
                console.log('Modal分店已設定為篩選器值:', filterSelect.value);
            } else if (storeSelect && storeSelect.options.length > 1) {
                // 如果filterSelect没有值，但storeSelect有选项，使用第一个选项
                storeSelect.value = storeSelect.options[1].value; // 跳过"请选择分店"选项
                console.log('Modal分店已設定為預設值:', storeSelect.value);
            } else if (storeSelect && storeSelect.options.length === 1) {
                // 如果只有一个选项（通常是"请选择分店"），尝试重新加载分店数据
                console.log('Modal分店選擇器只有一個選項，嘗試重新載入分店資料');
                loadStoresToModal();
            } else {
                console.log('無法設定Modal分店預設值');
            }
            
            // Modal開啟後初始化多服务功能
            console.log('準備初始化多服务功能');
            setTimeout(() => {
                console.log('執行多服务功能初始化');
                initMultiService();
                // 重置服务表单，但保持计数器为1（因为第一行已经存在）
                resetServicesFormKeepCounter();
                // 重新初始化介绍人搜索功能（确保Modal打开后能正常工作）
                initializeReferrerNameSearch();
                // 更新套票顯示
                if (typeof updateAppointmentSelectedPackagesDisplay === 'function') {
                    updateAppointmentSelectedPackagesDisplay();
                }
            }, 100);
        }
    } else {
        console.log('找不到新增預約Modal元素');
    }
}

// 获取当前日期字符串
function getCurrentDateStr() {
    const today = new Date();
    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, '0');
    const day = String(today.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

// 初始化多服务功能
function initMultiService() {
    console.log('初始化多服务功能');
    
    // 绑定新增服务按钮事件
    const addServiceBtn = document.getElementById('addServiceBtn');
    if (addServiceBtn) {
        addServiceBtn.addEventListener('click', addServiceRow);
    }
    
    // 绑定服务搜索事件
    bindServiceSearchEvents();
    
    // 绑定第一行的服务搜索
    bindServiceSearchForRow(0);
}

// 添加服务行
function addServiceRow() {
    console.log('添加服务行');
    const servicesContainer = document.getElementById('servicesContainer');
    const currentRowCount = servicesContainer.children.length;
    const newRow = currentRowCount;
    
    const newRowHtml = `
        <div class="row g-2 mb-2" id="serviceRow${newRow}">
            <div class="col-md-4 position-relative">
                <div class="input-group">
                    <input
                        type="text"
                        class="form-control service-search"
                        name="service_search_${newRow}"
                        placeholder="請輸入服務編號或名稱搜尋"
                        autocomplete="off"
                        data-row="${newRow}"
                    />
                    <button
                        class="btn btn-outline-secondary service-search-btn"
                        type="button"
                        data-row="${newRow}"
                        style="display: none;"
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
                    data-row="${newRow}"
                ></div>
            </div>
            <div class="col-md-3">
                <input
                    type="text"
                    class="form-control service-name"
                    name="service_name_${newRow}"
                    placeholder="服務名稱"
                    readonly
                />
            </div>
            <div class="col-md-2">
                <input
                    type="number"
                    class="form-control service-price"
                    name="service_price_${newRow}"
                    placeholder="價格"
                    min="0"
                    step="0.01"
                />
            </div>
            <div class="col-md-2">
                <input
                    type="hidden"
                    class="service-id"
                    name="service_id_${newRow}"
                />
                <button
                    type="button"
                    class="btn btn-outline-danger btn-sm remove-service"
                    data-row="${newRow}"
                >
                    <i class="bi bi-trash"></i> 移除
                </button>
            </div>
        </div>
    `;
    
    servicesContainer.insertAdjacentHTML('beforeend', newRowHtml);
    
    // 绑定新行的服务搜索事件
    bindServiceSearchForRow(newRow);
    
    // 绑定移除按钮事件
    const removeBtn = document.querySelector(`button[data-row="${newRow}"].remove-service`);
    if (removeBtn) {
        removeBtn.addEventListener('click', function() {
            document.getElementById(`serviceRow${newRow}`).remove();
        });
    }
}

// 绑定服务搜索事件
function bindServiceSearchEvents() {
    console.log('绑定服务搜索事件');
    
    // 隱藏所有服務搜索按鈕
    document.querySelectorAll('.service-search-btn').forEach(btn => {
        btn.style.display = 'none';
    });
    
    // 不再需要按鈕點擊事件，因為已經改為輸入即搜索
}

// 绑定特定行的服务搜索
function bindServiceSearchForRow(row) {
    console.log('绑定服务搜索行:', row);
    const searchInput = document.querySelector(`input[data-row="${row}"].service-search`);
    const resultContainer = document.querySelector(`.service-search-result[data-row="${row}"]`);
    
    if (searchInput && resultContainer) {
        searchInput.oninput = null; // Remove previous listener
        searchInput.oninput = function() {
            if (this.value.length >= 1) {
                performServiceSearch(this.value, resultContainer, row);
            } else {
                resultContainer.style.display = 'none';
            }
        };
    }
}

// 执行服务搜索
function performServiceSearch(keyword, resultContainer, row) {
    console.log('执行服务搜索:', keyword, '行:', row);
    fetch(`/api/services?search=${encodeURIComponent(keyword)}`)
        .then(res => res.json())
        .then(data => {
            console.log('服务搜索结果:', data);
            if (data.success && data.services && data.services.length > 0) {
                displayServiceSearchResults(data.services, resultContainer, row);
            } else {
                resultContainer.innerHTML = '<div class="list-group-item text-muted">查無資料</div>';
                resultContainer.style.display = 'block';
            }
        })
        .catch(error => {
            console.error('搜尋服務失敗:', error);
            resultContainer.innerHTML = '<div class="list-group-item text-danger">搜尋失敗</div>';
            resultContainer.style.display = 'block';
        });
}

// 显示服务搜索结果
function displayServiceSearchResults(services, container, row) {
    container.innerHTML = '';
    services.forEach(service => {
        const item = document.createElement('div');
        item.className = 'list-group-item list-group-item-action';
        item.innerHTML = `
            <div>
                <strong>${service.service_id} - ${service.service_name}</strong><br>
                <small class="text-muted">價格: $${service.price}</small>
            </div>
        `;
        
        item.addEventListener('click', function() {
            selectService(service.service_id, service.service_name, service.price, row);
        });
        
        container.appendChild(item);
    });
    container.style.display = 'block';
}

// 选择服务
function selectService(serviceId, serviceName, price, row) {
    console.log('选择服务:', serviceId, serviceName, price, '行:', row);
    
    const searchInput = document.querySelector(`input[data-row="${row}"].service-search`);
    const nameInput = document.querySelector(`input[name="service_name_${row}"]`);
    const priceInput = document.querySelector(`input[name="service_price_${row}"]`);
    const idInput = document.querySelector(`input[name="service_id_${row}"]`);
    const resultContainer = document.querySelector(`.service-search-result[data-row="${row}"]`);
    
    console.log('找到的元素:', {
        searchInput: !!searchInput,
        nameInput: !!nameInput,
        priceInput: !!priceInput,
        idInput: !!idInput,
        resultContainer: !!resultContainer
    });
    
    // 填充搜索输入框
    if (searchInput) {
        searchInput.value = `${serviceId} - ${serviceName}`;
        console.log('填充搜索输入框:', searchInput.value);
    }
    
    // 填充其他字段
    if (nameInput) nameInput.value = serviceName;
    if (priceInput) priceInput.value = price;
    if (idInput) idInput.value = serviceId;
    
    // 隐藏搜索结果
    if (resultContainer) resultContainer.style.display = 'none';
}

// 重置服务表单但保持计数器
function resetServicesFormKeepCounter() {
    console.log('重置服务表单但保持计数器');
    const servicesContainer = document.getElementById('servicesContainer');
    if (servicesContainer) {
        // 清空所有服务行
        servicesContainer.innerHTML = '';
        
        // 重新添加第一行
        addServiceRow();
    }
}

// 香港身份證號碼格式化函數（全局函數，供其他地方使用）
function formatHongKongIdNumber(value) {
    if (!value) return value;
    
    // 移除所有已存在的括号和空格
    let cleanValue = value.replace(/[()\s]/g, '');
    
    // 檢查是否符合香港身份證格式：字母開頭，後面跟6個數字，然後第7個字符（數字或字母）
    const hkIdPattern = /^([A-Z])(\d{6})([0-9A-Z])$/i;
    const match = cleanValue.match(hkIdPattern);
    
    if (match) {
        // 格式化為：字母 + 6個數字 + (第7個字符)
        return match[1].toUpperCase() + match[2] + '(' + match[3].toUpperCase() + ')';
    }
    
    return value;
}

// 初始化会员搜索功能
function initializeAppointmentMemberSearch() {
    console.log('初始化會員搜尋功能');
    
    // 會員編號搜尋
    const memberIdInput = document.getElementById('appointmentMemberId');
    const searchMemberIdBtn = document.getElementById('searchAppointmentMemberIdBtn');
    const memberIdSearchResult = document.getElementById('appointmentMemberIdSearchResult');
    
    // 隱藏搜索按鈕，使用輸入即搜索
    if (searchMemberIdBtn) searchMemberIdBtn.style.display = 'none';
    
    if (memberIdInput && memberIdSearchResult) {
        memberIdInput.oninput = null; // Remove previous listener
        
        // 輸入即搜索（使用防抖）
        let searchTimeout;
        memberIdInput.oninput = () => {
            clearTimeout(searchTimeout);
            const keyword = memberIdInput.value.trim();
            if (keyword.length >= 2) {
                searchTimeout = setTimeout(() => {
                    searchAppointmentMembers('member_id', keyword, memberIdSearchResult);
                }, 300);
            } else {
                memberIdSearchResult.style.display = 'none';
            }
        };
    }
    
    // 證件號碼搜尋
    const idNumberInput = document.getElementById('appointmentIdNumber');
    const searchIdNumberBtn = document.getElementById('searchAppointmentIdNumberBtn');
    const idNumberSearchResult = document.getElementById('appointmentIdNumberSearchResult');
    const idTypeSelect = document.getElementById('appointmentIdType');
    
    // 隱藏搜索按鈕，使用輸入即搜索
    if (searchIdNumberBtn) searchIdNumberBtn.style.display = 'none';
    
    if (idNumberInput && idNumberSearchResult) {
        idNumberInput.oninput = null; // Remove previous listener
        idNumberInput.onblur = null; // Remove previous listener
        
        // 輸入即搜索（使用防抖）
        let searchTimeout;
        
        // 香港身份證格式化處理
        idNumberInput.addEventListener('input', function() {
            clearTimeout(searchTimeout);
            const idType = idTypeSelect ? idTypeSelect.value : '';
            
            // 只在選擇"香港身份證"時進行格式化
            if (idType === '香港身份證') {
                const currentValue = this.value;
                // 移除已存在的括号以便處理
                const cleanValue = currentValue.replace(/[()\s]/g, '');
                
                // 如果已經有7個字符（字母+6個數字+第7個字符），進行格式化
                if (cleanValue.length === 7 && /^[A-Z]\d{6}[0-9A-Z]$/i.test(cleanValue)) {
                    const formatted = formatHongKongIdNumber(cleanValue);
                    // 只在格式化結果不同時才更新，避免光標位置問題
                    if (formatted !== currentValue) {
                        const cursorPos = this.selectionStart;
                        this.value = formatted;
                        // 嘗試保持光標位置，但通常會移動到末尾
                        this.setSelectionRange(formatted.length, formatted.length);
                    }
                }
                
                // 搜尋功能：使用清理後的值進行搜尋（防抖）
                if (cleanValue.length >= 2) {
                    searchTimeout = setTimeout(() => {
                    searchAppointmentMembers('id_number', cleanValue, idNumberSearchResult);
                    }, 300);
                } else {
                    idNumberSearchResult.style.display = 'none';
                }
            } else {
                // 非香港身份證，使用原有邏輯（防抖）
                if (this.value.length >= 2) {
                    searchTimeout = setTimeout(() => {
                    searchAppointmentMembers('id_number', this.value, idNumberSearchResult);
                    }, 300);
                } else {
                    idNumberSearchResult.style.display = 'none';
                }
            }
        });
        
        // 失去焦點時也進行格式化（確保格式正確）
        idNumberInput.addEventListener('blur', function() {
            const idType = idTypeSelect ? idTypeSelect.value : '';
            if (idType === '香港身份證' && this.value) {
                const cleanValue = this.value.replace(/[()\s]/g, '');
                if (cleanValue.length === 7 && /^[A-Z]\d{6}[0-9A-Z]$/i.test(cleanValue)) {
                    const formatted = formatHongKongIdNumber(cleanValue);
                    if (formatted !== this.value) {
                        this.value = formatted;
                    }
                }
            }
        });
        
        // 證件類別變更時，如果已有輸入值且符合格式，自動格式化
        if (idTypeSelect) {
            idTypeSelect.addEventListener('change', function() {
                if (this.value === '香港身份證' && idNumberInput.value) {
                    const cleanValue = idNumberInput.value.replace(/[()\s]/g, '');
                    if (cleanValue.length === 7 && /^[A-Z]\d{6}[0-9A-Z]$/i.test(cleanValue)) {
                        const formatted = formatHongKongIdNumber(cleanValue);
                        idNumberInput.value = formatted;
                    }
                }
            });
        }
    }
    
    // 中文姓名搜尋
    const nameZhInput = document.getElementById('appointmentCustomerName');
    const searchNameZhBtn = document.getElementById('searchAppointmentNameZhBtn');
    const nameZhSearchResult = document.getElementById('appointmentNameZhSearchResult');
    
    // 隱藏搜索按鈕，使用輸入即搜索
    if (searchNameZhBtn) searchNameZhBtn.style.display = 'none';
    
    if (nameZhInput && nameZhSearchResult) {
        nameZhInput.oninput = null; // Remove previous listener
        
        // 輸入即搜索（使用防抖）
        let searchTimeout;
        nameZhInput.oninput = () => {
            clearTimeout(searchTimeout);
            const keyword = nameZhInput.value.trim();
            if (keyword.length >= 1) {
                searchTimeout = setTimeout(() => {
                    searchAppointmentMembers('name_zh', keyword, nameZhSearchResult);
                }, 300);
            } else {
                nameZhSearchResult.style.display = 'none';
            }
        };
    }
    
    // 電話搜尋
    const phoneInput = document.getElementById('appointmentPhone');
    const searchPhoneBtn = document.getElementById('searchAppointmentPhoneBtn');
    const phoneSearchResult = document.getElementById('appointmentPhoneSearchResult');
    
    // 隱藏搜索按鈕，使用輸入即搜索
    if (searchPhoneBtn) searchPhoneBtn.style.display = 'none';
    
    if (phoneInput && phoneSearchResult) {
        phoneInput.oninput = null; // Remove previous listener
        
        // 輸入即搜索（使用防抖）
        let searchTimeout;
        phoneInput.oninput = () => {
            clearTimeout(searchTimeout);
            const keyword = phoneInput.value.trim();
            if (keyword.length >= 2) {
                searchTimeout = setTimeout(() => {
                    searchAppointmentMembers('phone', keyword, phoneSearchResult);
                }, 300);
            } else {
                phoneSearchResult.style.display = 'none';
            }
        };
    }
}

// 搜索预约会员
function searchAppointmentMembers(field, keyword, resultContainer) {
    console.log('搜索会员:', field, keyword);
    fetch(`/api/members/search?field=${encodeURIComponent(field)}&keyword=${encodeURIComponent(keyword)}`)
        .then(res => res.json())
        .then(data => {
            console.log('会员搜索结果:', data);
            if (data.success && data.members && data.members.length > 0) {
                displayAppointmentMemberSearchResults(data.members, resultContainer);
            } else {
                resultContainer.innerHTML = '<div class="list-group-item text-muted">查無資料</div>';
                resultContainer.style.display = 'block';
            }
        })
        .catch(error => {
            console.error('搜尋會員失敗:', error);
            resultContainer.innerHTML = '<div class="list-group-item text-danger">搜尋失敗</div>';
            resultContainer.style.display = 'block';
        });
}

// 显示预约会员搜索结果
function displayAppointmentMemberSearchResults(members, container) {
    container.innerHTML = '';
    members.forEach(member => {
        const nameZh = member.name_zh || member.nameZh || member.member_name || '';
        const nameEn = member.name_en || member.nameEn || member.NameEn || member.Name_EN || '';
        const memberId = member.member_id || member.memberId || '';
        const phone = member.phone || '';
        const idNumber = member.id_number || '';
        const idType = member.id_type || '';
        // 获取性别，尝试多个可能的字段名，确保能正确获取
        let gender = member.gender || member.Gender || member.sex || '';
        // 如果gender是空字符串或null/undefined，再尝试一次
        if (!gender && member.gender !== undefined) {
            gender = member.gender;
        }
        
        // 提取出生日期
        const birthday = member.birthday || '';
        
        console.log('会员数据 (shared modal):', {
            member_id: memberId,
            name_zh: nameZh,
            gender: gender,
            gender_raw: member.gender,
            Gender: member.Gender,
            sex: member.sex,
            birthday: birthday,
            birthday_raw: member.birthday,
            birthday_type: typeof member.birthday,
            allFields: Object.keys(member),
            fullMember: member
        });
        
        const item = document.createElement('div');
        item.className = 'list-group-item list-group-item-action';
        item.innerHTML = `
            <div>
                <strong>${nameZh} ${nameEn}</strong><br>
                <small class="text-muted">編號: ${memberId} | 電話: ${phone}</small>
                ${gender ? `<br><small class="text-info">性別: ${gender}</small>` : ''}
            </div>
        `;
        
        item.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            
            console.log('========== 点击会员事件 ==========');
            console.log('点击会员，传递的gender值:', gender);
            console.log('gender类型:', typeof gender);
            console.log('gender是否为空:', !gender || gender === '');
            console.log('完整member对象:', member);
            console.log('member.gender原始值:', member.gender);
            console.log('member.Gender值:', member.Gender);
            console.log('member.sex值:', member.sex);
            console.log('member对象所有键:', Object.keys(member));
            console.log('================================');
            
            // 确保传递性别信息 - 优先使用原始member对象中的gender
            let finalGender = '';
            if (member.gender) {
                finalGender = String(member.gender).trim();
            } else if (member.Gender) {
                finalGender = String(member.Gender).trim();
            } else if (member.sex) {
                finalGender = String(member.sex).trim();
            } else if (gender) {
                finalGender = String(gender).trim();
            }
            
            console.log('最终传递给selectAppointmentMember的gender值:', finalGender, '类型:', typeof finalGender);
            console.log('会员birthday字段:', member.birthday, '类型:', typeof member.birthday);
            console.log('会员对象完整数据:', member);
            
            // 立即调用，不延迟，传递完整的会员对象以便获取生日和年龄信息
            selectAppointmentMemberWithFullData(member, finalGender);
        });
        
        container.appendChild(item);
    });
    container.style.display = 'block';
}

// 选择预约会员并自动填充（使用完整会员对象）
function selectAppointmentMemberWithFullData(member, gender) {
    const nameZh = member.name_zh || member.nameZh || member.member_name || '';
    // 尝试多种可能的英文名字段名
    const nameEn = member.name_en || member.nameEn || member.NameEn || member.Name_EN || member.name_EN || '';
    const memberId = member.id || '';
    const memberIdCode = member.member_id || member.memberId || '';
    const phone = member.phone || '';
    const idNumber = member.id_number || '';
    const idType = member.id_type || '';
    
    // 调试：打印所有可能的nameEn字段值
    console.log('🔍 提取英文名 - 所有可能的字段值:', {
        'member.name_en': member.name_en,
        'member.nameEn': member.nameEn,
        'member.NameEn': member.NameEn,
        'member.Name_EN': member.Name_EN,
        'member.name_EN': member.name_EN,
        '最终nameEn': nameEn,
        'member对象所有键': Object.keys(member)
    });
    // 提取出生日期，尝试多个可能的字段名
    let birthday = member.birthday || member.Birthday || member.birth_date || member.birthDate || '';
    
    // 如果birthday是null或undefined，确保转换为空字符串
    if (birthday === null || birthday === undefined) {
        birthday = '';
    }
    
    console.log('選擇會員並自動填充 (shared modal - 完整數據):', {
        memberId, nameZh, nameEn, memberIdCode, phone, idNumber, idType, gender, birthday,
        birthday_raw: member.birthday,
        Birthday: member.Birthday,
        birth_date: member.birth_date,
        name_en_raw: member.name_en,
        nameEn_raw: member.nameEn,
        NameEn_raw: member.NameEn,
        allMemberKeys: Object.keys(member)
    });
    
    // 调用原有的填充函数
    selectAppointmentMember(memberId, nameZh, nameEn, memberIdCode, phone, idNumber, idType, gender);
    
    // 填充出生日期
    const birthdayInput = document.getElementById('appointmentBirthday');
    console.log('🔍 檢查出生日期填充:', {
        birthdayInput: !!birthdayInput,
        birthday: birthday,
        birthdayType: typeof birthday,
        memberObject: member
    });
    
    if (birthdayInput) {
        if (birthday && birthday.trim() !== '') {
            // 确保日期格式正确（YYYY-MM-DD）
            let formattedBirthday = birthday.trim();
            // 如果日期格式不完整，尝试修复
            if (formattedBirthday && !formattedBirthday.match(/^\d{4}-\d{2}-\d{2}$/)) {
                // 尝试解析其他格式
                try {
                    const date = new Date(formattedBirthday);
                    if (!isNaN(date.getTime())) {
                        const year = date.getFullYear();
                        const month = String(date.getMonth() + 1).padStart(2, '0');
                        const day = String(date.getDate()).padStart(2, '0');
                        formattedBirthday = `${year}-${month}-${day}`;
                    }
                } catch (e) {
                    console.warn('日期格式转换失败:', e);
                }
            }
            
            birthdayInput.value = formattedBirthday;
            console.log('✅ 自動填入出生日期（來自會員資料）:', formattedBirthday, '到字段:', birthdayInput.id);
            
            // 触发change和input事件，确保值被正确设置
            birthdayInput.dispatchEvent(new Event('change', { bubbles: true }));
            birthdayInput.dispatchEvent(new Event('input', { bubbles: true }));
            
            // 同时尝试填充另一个可能的字段ID（如果存在）
            const alternateBirthdayInput = document.getElementById('memberBirthday');
            if (alternateBirthdayInput && alternateBirthdayInput !== birthdayInput) {
                alternateBirthdayInput.value = formattedBirthday;
                alternateBirthdayInput.dispatchEvent(new Event('change', { bubbles: true }));
                alternateBirthdayInput.dispatchEvent(new Event('input', { bubbles: true }));
                console.log('✅ 同時填充了備用出生日期字段: memberBirthday');
            }
            
            // 触发验证函数（如果存在）
            if (typeof validateBirthdayYear === 'function') {
                validateBirthdayYear(birthdayInput);
            }
            
            // 延迟多次设置，防止被其他清空操作覆盖（Modal显示时会清空表单）
            const savedBirthday = formattedBirthday;
            const retryFill = () => {
                if (birthdayInput && birthdayInput.value !== savedBirthday && savedBirthday) {
                    console.log('⚠️ 出生日期被清空，重新填充...', savedBirthday);
                    birthdayInput.value = savedBirthday;
                    birthdayInput.dispatchEvent(new Event('change', { bubbles: true }));
                    birthdayInput.dispatchEvent(new Event('input', { bubbles: true }));
                }
            };
            
            // 多次尝试填充，防止被清空操作覆盖
            setTimeout(retryFill, 100);
            setTimeout(retryFill, 300);
            setTimeout(retryFill, 500);
            setTimeout(retryFill, 1000);
            
            // 监听input事件，如果值被清空则重新填充
            const fillListener = () => {
                if (birthdayInput.value !== savedBirthday && savedBirthday) {
                    console.log('🔔 检测到出生日期被清空，重新填充...', savedBirthday);
                    birthdayInput.value = savedBirthday;
                    birthdayInput.dispatchEvent(new Event('change', { bubbles: true }));
                }
            };
            
            // 添加监听器（在Modal关闭时移除）
            birthdayInput.addEventListener('input', fillListener, { once: false });
            
            // 在Modal关闭时移除监听器
            const modal = document.getElementById('newAppointmentModal');
            if (modal) {
                const removeListener = () => {
                    birthdayInput.removeEventListener('input', fillListener);
                    modal.removeEventListener('hidden.bs.modal', removeListener);
                };
                modal.addEventListener('hidden.bs.modal', removeListener);
            }
        } else {
            birthdayInput.value = '';
            console.log('ℹ️ 沒有出生日期資料，清空出生日期欄位');
        }
    } else {
        console.warn('⚠️ 找不到出生日期輸入框 (appointmentBirthday)');
    }
}

// 选择预约会员并自动填充
function selectAppointmentMember(memberId, nameZh, nameEn, memberIdCode, phone, idNumber, idType, gender) {
    console.log('選擇會員並自動填充 (shared modal):', {
        memberId, nameZh, nameEn, memberIdCode, phone, idNumber, idType, gender
    });
    
    // 填充表單欄位
    if (document.getElementById('appointmentCustomerName')) {
        document.getElementById('appointmentCustomerName').value = nameZh;
    }
    const customerNameEnInput = document.getElementById('appointmentCustomerNameEn');
    if (customerNameEnInput) {
        // 保存英文名，防止被清空操作覆盖
        const savedNameEn = nameEn || '';
        customerNameEnInput.value = savedNameEn;
        
        // 触发事件，确保其他依赖此字段的代码能够响应
        customerNameEnInput.dispatchEvent(new Event('input', { bubbles: true }));
        customerNameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
        console.log('✅ 已填充英文姓名:', savedNameEn, '到字段:', customerNameEnInput.id);
        
        // 延迟再次设置，防止被其他清空操作覆盖
        setTimeout(() => {
            if (customerNameEnInput && customerNameEnInput.value !== savedNameEn && savedNameEn) {
                customerNameEnInput.value = savedNameEn;
                customerNameEnInput.dispatchEvent(new Event('input', { bubbles: true }));
                customerNameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
                console.log('✅ 延迟重新填充英文姓名:', savedNameEn);
            }
        }, 100);
        
        // 监听input事件，如果值被清空则重新填充
        const fillListener = () => {
            if (customerNameEnInput.value !== savedNameEn && savedNameEn) {
                setTimeout(() => {
                    if (customerNameEnInput.value !== savedNameEn) {
                        customerNameEnInput.value = savedNameEn;
                        customerNameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                }, 50);
            }
        };
        
        // 添加监听器（在Modal关闭时移除）
        customerNameEnInput.addEventListener('input', fillListener, { once: false });
        
        // 在Modal关闭时移除监听器
        const modal = document.getElementById('newAppointmentModal');
        if (modal) {
            const removeListener = () => {
                customerNameEnInput.removeEventListener('input', fillListener);
                modal.removeEventListener('hidden.bs.modal', removeListener);
            };
            modal.addEventListener('hidden.bs.modal', removeListener);
        }
    } else {
        console.warn('⚠️ 找不到英文姓名輸入框 (appointmentCustomerNameEn)');
    }
    if (document.getElementById('appointmentMemberId')) {
        document.getElementById('appointmentMemberId').value = memberIdCode;
    }
    if (document.getElementById('appointmentIdNumber')) {
        // 設置證件號碼，如果是香港身份證且符合格式，進行格式化
        let formattedIdNumber = idNumber;
        if (idNumber && idType === '香港身份證') {
            formattedIdNumber = formatHongKongIdNumber(idNumber);
        }
        document.getElementById('appointmentIdNumber').value = formattedIdNumber;
    }
    if (document.getElementById('appointmentPhone')) {
        document.getElementById('appointmentPhone').value = phone;
    }

    // 設置證件類別
    if (document.getElementById('appointmentIdType') && idType) {
        const idTypeSelect = document.getElementById('appointmentIdType');
        for (let i = 0; i < idTypeSelect.options.length; i++) {
            if (idTypeSelect.options[i].value === idType) {
                idTypeSelect.selectedIndex = i;
                break;
            }
        }
        
        // 設置證件類別後，如果是香港身份證，重新格式化證件號碼
        if (idType === '香港身份證' && idNumber) {
            const formattedIdNumber = formatHongKongIdNumber(idNumber);
            const idNumberInput = document.getElementById('appointmentIdNumber');
            if (idNumberInput && formattedIdNumber !== idNumber) {
                idNumberInput.value = formattedIdNumber;
            }
        }
    }

    // 設置性別 - 使用下拉選擇框
    console.log('🔍 開始設置性別 (shared modal), 接收到的gender值:', gender, '類型:', typeof gender);
    console.log('🔍 當前頁面所有元素查找測試:', {
        byId: !!document.getElementById('genderSelect'),
        byName: !!document.querySelector('[name="gender"]'),
        inModal: !!document.querySelector('#newAppointmentModal #genderSelect'),
        modalVisible: document.getElementById('newAppointmentModal')?.classList.contains('show')
    });
    
    // 如果沒有性別資料，不設置
    if (!gender || String(gender).trim() === '') {
        console.log('ℹ️ 沒有性別資料 (shared modal):', gender);
        return;
    }
    
    // 處理可能的性別格式轉換（兼容不同格式）
    let genderValue = String(gender).trim();
    console.log('📝 原始性別值:', genderValue);
    
    // 格式轉換：M/F -> 男/女，Male/Female -> 男/女
    const genderMap = {
        'M': '男',
        'F': '女',
        'Male': '男',
        'Female': '女',
        'male': '男',
        'female': '女',
        'MALE': '男',
        'FEMALE': '女',
        '男': '男',
        '女': '女',
        '其他': '其他',
        'Other': '其他',
        'OTHER': '其他'
    };
    
    // 轉換為標準格式
    const originalValue = genderValue;
    if (genderMap[genderValue]) {
        genderValue = genderMap[genderValue];
    } else if (genderMap[genderValue.toUpperCase()]) {
        genderValue = genderMap[genderValue.toUpperCase()];
    } else if (genderMap[genderValue.toLowerCase()]) {
        genderValue = genderMap[genderValue.toLowerCase()];
    }
    
    console.log('📝 轉換後的性別值:', genderValue, '(原始:', originalValue, ')');
    
    // 定義性別設置函數 - 使用多種方式查找元素
    const setGender = () => {
        // 嘗試多種方式查找性別選擇框
        let genderSelect = document.getElementById('genderSelect');
        
        // 如果在模態框內查找
        if (!genderSelect) {
            const modal = document.getElementById('newAppointmentModal');
            if (modal) {
                genderSelect = modal.querySelector('#genderSelect');
            }
        }
        
        // 如果還是找不到，嘗試通過name屬性查找
        if (!genderSelect) {
            genderSelect = document.querySelector('[name="gender"]');
        }
        
        // 在模態框內通過name查找
        if (!genderSelect) {
            const modal = document.getElementById('newAppointmentModal');
            if (modal) {
                genderSelect = modal.querySelector('[name="gender"]');
            }
        }
        
        console.log('🔍 查找性別選擇框結果:', {
            byId: !!document.getElementById('genderSelect'),
            byModalQuery: !!document.querySelector('#newAppointmentModal #genderSelect'),
            byName: !!document.querySelector('[name="gender"]'),
            finalFound: !!genderSelect,
            element: genderSelect
        });
        
        if (!genderSelect) {
            console.error('❌ 找不到性別下拉選擇框 (shared modal)');
            // 列出所有可能的選擇框供調試
            const allSelects = document.querySelectorAll('select[name="gender"], #genderSelect');
            console.log('🔍 頁面上所有可能的性別選擇框:', Array.from(allSelects).map(s => ({
                id: s.id,
                name: s.name,
                parent: s.closest('.modal')?.id || 'no-modal'
            })));
            return false;
        }
        
        // 列出所有選項供調試
        const allOptions = Array.from(genderSelect.options).map((opt, idx) => ({
            index: idx,
            value: opt.value,
            text: opt.text,
            selected: opt.selected
        }));
        console.log('📋 性別選擇框所有選項:', allOptions);
        console.log('📋 當前選中值:', genderSelect.value);
        
        // 方法1: 直接設置value（最常用且最快的方法）
        const previousValue = genderSelect.value;
        genderSelect.value = genderValue;
        console.log('🔧 方法1: 設置value前:', previousValue, '設置值:', genderValue, '設置後:', genderSelect.value);
        
        // 驗證是否設置成功
        if (genderSelect.value === genderValue) {
            console.log('✅ 方法1成功 - 已設置性別為:', genderValue);
            // 觸發change事件確保UI更新和其他監聽器被觸發
            genderSelect.dispatchEvent(new Event('change', { bubbles: true }));
            // 也觸發input事件
            genderSelect.dispatchEvent(new Event('input', { bubbles: true }));
            return true;
        }
        
        console.warn('⚠️ 方法1失敗, 嘗試的值:', genderValue, '選擇框當前值:', genderSelect.value);
        
        // 方法2: 通過選項索引設置
        let found = false;
        for (let i = 0; i < genderSelect.options.length; i++) {
            const option = genderSelect.options[i];
            if (option.value === genderValue || 
                option.text === genderValue ||
                option.text.trim() === genderValue ||
                option.value.toLowerCase() === genderValue.toLowerCase()) {
                genderSelect.selectedIndex = i;
                console.log('✅ 方法2成功 - 通過選項匹配設置性別為:', genderSelect.value, '(索引:', i, ')');
                found = true;
                break;
            }
        }
        
        // 方法3: 如果還是失敗，嘗試部分匹配
        if (!found) {
            for (let i = 0; i < genderSelect.options.length; i++) {
                const option = genderSelect.options[i];
                const optionText = option.text.trim();
                const optionValue = option.value.trim();
                
                if (optionText.includes(genderValue) || 
                    genderValue.includes(optionText) ||
                    optionValue.includes(genderValue) ||
                    genderValue.includes(optionValue)) {
                    genderSelect.selectedIndex = i;
                    console.log('✅ 方法3成功 - 通過部分匹配設置性別為:', genderSelect.value);
                    found = true;
                    break;
                }
            }
        }
        
        if (found) {
            // 觸發change和input事件確保UI更新
            genderSelect.dispatchEvent(new Event('change', { bubbles: true }));
            genderSelect.dispatchEvent(new Event('input', { bubbles: true }));
            console.log('✅ 最終設置成功 - 性別為:', genderSelect.value);
            return true;
        } else {
            console.error('❌ 所有方法都失敗，無法設置性別。原始值:', originalValue, '轉換後:', genderValue);
            return false;
        }
    };
    
    // 立即嘗試設置
    let success = setGender();
    
    // 如果失敗，使用多個setTimeout重試（確保DOM已完全更新）
    if (!success && gender) {
        const retryTimes = [50, 100, 200, 300, 500];
        retryTimes.forEach((delay, index) => {
            setTimeout(() => {
                const genderSelect = document.getElementById('genderSelect') || 
                                    document.querySelector('#newAppointmentModal #genderSelect') ||
                                    document.querySelector('[name="gender"]');
                if (genderSelect && (genderSelect.value === '' || genderSelect.value !== genderValue)) {
                    console.log(`🔄 第${index + 1}次重試設置性別 (延遲${delay}ms)...`);
                    const retrySuccess = setGender();
                    if (retrySuccess) {
                        console.log('✅ 重試成功！');
                    }
                }
            }, delay);
        });
    }

    // 隱藏所有搜尋結果
    const searchResults = [
        'appointmentMemberIdSearchResult',
        'appointmentIdNumberSearchResult',
        'appointmentNameZhSearchResult',
        'appointmentPhoneSearchResult'
    ];

    searchResults.forEach(id => {
        const element = document.getElementById(id);
        if (element) {
            element.style.display = 'none';
        }
    });
}

// 使用他人套票功能（预约用）- 多選模式
let selectedOthersPackagesInAppointment = []; // ✅ 改為數組支持多選
let appointmentOthersPackageSearchTimeout = null;

function initializeAppointmentOthersPackageFeature() {
    const useBtn = document.getElementById('useOthersPackageInAppointmentBtn');
    const clearAllBtn = document.getElementById('clearAllAppointmentOthersPackagesBtn');
    const finishBtn = document.getElementById('finishAppointmentSelectingPackagesBtn');
    
    if (useBtn) {
        useBtn.addEventListener('click', function() {
            const modal = new bootstrap.Modal(document.getElementById('useOthersPackageInAppointmentModal'));
            modal.show();
            // 清空搜索欄位
            document.getElementById('appointmentOthersPackageMemberId').value = '';
            document.getElementById('appointmentOthersPackagePhone').value = '';
            document.getElementById('appointmentOthersPackageName').value = '';
            document.getElementById('appointmentOthersPackageListContainer').style.display = 'none';
            // 更新彈窗中的計數
            updateAppointmentModalSelectedCount();
        });
    }
    
    if (clearAllBtn) {
        clearAllBtn.addEventListener('click', function() {
            if (confirm('確定要清空所有已選套票嗎？')) {
                selectedOthersPackagesInAppointment = [];
                updateAppointmentSelectedPackagesDisplay();
            }
        });
    }
    
    if (finishBtn) {
        finishBtn.addEventListener('click', function() {
            // 關閉彈窗
            const modal = bootstrap.Modal.getInstance(document.getElementById('useOthersPackageInAppointmentModal'));
            if (modal) modal.hide();
            
            // 移除彈窗提示，避免卡住（用戶已通過界面看到選擇的套票）
            // if (selectedOthersPackagesInAppointment.length > 0) {
            //     showMessage(`✅ 已選擇 ${selectedOthersPackagesInAppointment.length} 張套票`, 'success');
            // }
        });
    }
    
    // 添加實時模糊搜索功能
    const memberIdInput = document.getElementById('appointmentOthersPackageMemberId');
    const phoneInput = document.getElementById('appointmentOthersPackagePhone');
    const nameInput = document.getElementById('appointmentOthersPackageName');
    
    if (memberIdInput) {
        memberIdInput.addEventListener('input', handleAppointmentOthersPackageSearch);
    }
    if (phoneInput) {
        phoneInput.addEventListener('input', handleAppointmentOthersPackageSearch);
    }
    if (nameInput) {
        nameInput.addEventListener('input', handleAppointmentOthersPackageSearch);
    }
}

function handleAppointmentOthersPackageSearch() {
    clearTimeout(appointmentOthersPackageSearchTimeout);
    
    const memberId = document.getElementById('appointmentOthersPackageMemberId').value.trim();
    const phone = document.getElementById('appointmentOthersPackagePhone').value.trim();
    const name = document.getElementById('appointmentOthersPackageName').value.trim();
    
    if (!memberId && !phone && !name) {
        document.getElementById('appointmentOthersPackageListContainer').style.display = 'none';
        return;
    }
    
    appointmentOthersPackageSearchTimeout = setTimeout(() => {
        searchAppointmentOthersPackages();
    }, 300);
}

async function searchAppointmentOthersPackages() {
    const memberId = document.getElementById('appointmentOthersPackageMemberId').value.trim();
    const phone = document.getElementById('appointmentOthersPackagePhone').value.trim();
    const name = document.getElementById('appointmentOthersPackageName').value.trim();
    
    if (!memberId && !phone && !name) {
        document.getElementById('appointmentOthersPackageListContainer').style.display = 'none';
        return;
    }
    
    try {
        const listContainer = document.getElementById('appointmentOthersPackageListContainer');
        const list = document.getElementById('appointmentOthersPackageList');
        list.innerHTML = '<tr><td colspan="6" class="text-center"><i class="bi bi-hourglass-split"></i> 搜索中...</td></tr>';
        listContainer.style.display = 'block';
        
        const params = new URLSearchParams();
        if (memberId) params.append('member_id', memberId);
        if (phone) params.append('phone', phone);
        if (name) params.append('name', name);
        
        const response = await fetch(`/api/member_packages/search?${params.toString()}`);
        const data = await response.json();
        
        if (data.success) {
            displayAppointmentOthersPackages(data.packages);
        } else {
            list.innerHTML = `<tr><td colspan="6" class="text-center text-danger"><i class="bi bi-exclamation-triangle"></i> ${data.message || '查詢套票失敗'}</td></tr>`;
        }
    } catch (error) {
        console.error('查詢套票錯誤:', error);
        const list = document.getElementById('appointmentOthersPackageList');
        list.innerHTML = `<tr><td colspan="6" class="text-center text-danger"><i class="bi bi-exclamation-triangle"></i> 查詢失敗: ${error.message}</td></tr>`;
    }
}

function displayAppointmentOthersPackages(packages) {
    const listContainer = document.getElementById('appointmentOthersPackageListContainer');
    const list = document.getElementById('appointmentOthersPackageList');
    const countBadge = document.getElementById('appointmentOthersPackageCount');
    
    if (!packages || packages.length === 0) {
        list.innerHTML = '<tr><td colspan="6" class="text-center text-muted"><i class="bi bi-inbox"></i> 未找到可用套票</td></tr>';
        if (countBadge) countBadge.textContent = '0';
        listContainer.style.display = 'block';
        return;
    }
    
    if (countBadge) countBadge.textContent = packages.length;
    
    list.innerHTML = packages.map(pkg => {
        const escapedMemberId = (pkg.member_id || '').replace(/'/g, "\\'");
        const escapedMemberName = (pkg.member_name || '').replace(/'/g, "\\'");
        const escapedPackageName = (pkg.package_name || '').replace(/'/g, "\\'");
        
        const expiryDate = pkg.expiry_date;
        let expiryDisplay = '無限期';
        
        if (expiryDate) {
            const today = new Date();
            const expiry = new Date(expiryDate);
            const daysLeft = Math.ceil((expiry - today) / (1000 * 60 * 60 * 24));
            
            if (daysLeft < 0) {
                expiryDisplay = `<span class="text-danger">${expiryDate} (已過期)</span>`;
            } else if (daysLeft <= 30) {
                expiryDisplay = `<span class="text-warning">${expiryDate} (${daysLeft}天)</span>`;
            } else {
                expiryDisplay = expiryDate;
            }
        }
        
        return `
        <tr>
            <td><strong>${pkg.member_id || '-'}</strong></td>
            <td>${pkg.member_name || '-'}${pkg.member_name_en ? '<br><small class="text-muted">' + pkg.member_name_en + '</small>' : ''}</td>
            <td><span class="badge bg-info">${pkg.package_name || '-'}</span></td>
            <td><strong class="text-primary">${pkg.remaining_services || 0}</strong>/${pkg.total_services || 0}</td>
            <td>${expiryDisplay}</td>
            <td>
                <button class="btn btn-sm btn-success select-package-btn" data-package-id="${pkg.id}" onclick="selectAppointmentOthersPackage(${pkg.id}, '${escapedMemberId}', '${escapedMemberName}', '${escapedPackageName}', ${pkg.remaining_services})">
                    <i class="bi bi-check-circle"></i> 選擇
                </button>
            </td>
        </tr>
        `;
    }).join('');
    
    listContainer.style.display = 'block';
}

function selectAppointmentOthersPackage(packageId, memberId, memberName, packageName, remainingServices) {
    // ✅ 檢查是否已選擇
    const alreadySelected = selectedOthersPackagesInAppointment.some(pkg => pkg.id === packageId);
    
    if (alreadySelected) {
        // 顯示輕量級提示：按鈕閃爍提示和toast通知
        const button = document.querySelector(`button[data-package-id="${packageId}"]`) || 
                        document.querySelector(`button[onclick*="selectAppointmentOthersPackage(${packageId}"]`);
        if (button) {
            button.classList.add('btn-warning', 'pulse-animation');
            const originalHTML = button.innerHTML;
            button.innerHTML = '<i class="bi bi-exclamation-triangle"></i> 已選擇';
            setTimeout(() => {
                button.classList.remove('btn-warning', 'pulse-animation');
                button.innerHTML = originalHTML;
            }, 1500);
        }
        showToastNotification('⚠️ 此套票已被選擇', 'warning');
        return;
    }
    
    // ✅ 添加到已選列表
    selectedOthersPackagesInAppointment.push({
        id: packageId,
        member_id: memberId,
        member_name: memberName,
        package_name: packageName,
        remaining_services: remainingServices
    });
    
    // ✅ 更新顯示
    updateAppointmentSelectedPackagesDisplay();
    
    // ✅ 自動填充服務到預約中
    addAppointmentServiceForOthersPackage(packageName);
    
    // ✅ 輕量級視覺反饋：改變按鈕狀態並顯示成功提示
    const button = document.querySelector(`button[data-package-id="${packageId}"]`) || 
                    document.querySelector(`button[onclick*="selectAppointmentOthersPackage(${packageId}"]`);
    if (button) {
        // 改變按鈕為成功狀態
        button.classList.remove('btn-success');
        button.classList.add('btn-success', 'pulse-animation');
        button.innerHTML = '<i class="bi bi-check-circle-fill"></i> 已選擇';
        button.disabled = true;
        button.style.cursor = 'not-allowed';
        
        // 2秒後移除動畫（但保持已選擇狀態）
        setTimeout(() => {
            button.classList.remove('pulse-animation');
            button.innerHTML = '<i class="bi bi-check-circle"></i> 已選擇';
            button.style.opacity = '0.7';
        }, 2000);
    }
    
    // ✅ 顯示輕量級toast提示（非彈窗）
    showToastNotification(`✅ 已選擇套票：${packageName}`, 'success');
    
    console.log('✅ 當前已選套票:', selectedOthersPackagesInAppointment);
}

// 更新預約頁面已選套票顯示
function updateAppointmentSelectedPackagesDisplay() {
    const count = selectedOthersPackagesInAppointment.length;
    const container = document.getElementById('appointmentSelectedOthersPackagesContainer');
    const listDiv = document.getElementById('appointmentSelectedOthersPackagesList');
    const countSpan = document.getElementById('appointmentSelectedPackagesCount');
    const badge = document.getElementById('appointmentSelectedPackagesCountBadge');
    
    // 更新計數
    if (countSpan) countSpan.textContent = count;
    if (badge) {
        badge.textContent = count;
        badge.style.display = count > 0 ? 'inline-block' : 'none';
    }
    
    // 顯示/隱藏容器
    if (container) {
        container.style.display = count > 0 ? 'block' : 'none';
    }
    
    // 更新列表
    if (listDiv) {
        if (count === 0) {
            listDiv.innerHTML = '<p class="text-muted small mb-0">尚未選擇套票</p>';
        } else {
            listDiv.innerHTML = selectedOthersPackagesInAppointment.map((pkg, index) => `
                <div class="alert alert-info alert-sm mb-2 py-1 px-2 d-flex justify-content-between align-items-center">
                    <small>
                        <strong>${index + 1}.</strong> ${pkg.member_name} (${pkg.member_id})<br>
                        <span class="badge bg-primary">${pkg.package_name}</span>
                        <span class="text-muted">(剩餘 ${pkg.remaining_services} 次)</span>
                    </small>
                    <button type="button" class="btn btn-sm btn-outline-danger" onclick="removeAppointmentSelectedPackage(${pkg.id})" style="padding: 0.1rem 0.3rem;">
                        <i class="bi bi-x"></i>
                    </button>
                </div>
            `).join('');
        }
    }
    
    // 更新彈窗中的計數
    updateAppointmentModalSelectedCount();
}

// 更新預約彈窗中的已選計數
function updateAppointmentModalSelectedCount() {
    const modalCount = document.getElementById('appointmentModalSelectedCount');
    if (modalCount) {
        modalCount.textContent = selectedOthersPackagesInAppointment.length;
    }
}

// 顯示輕量級Toast通知（非彈窗）
function showToastNotification(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    if (!container) {
        console.warn('找不到toast容器');
        return;
    }
    
    // 創建toast元素
    const toast = document.createElement('div');
    toast.className = `toast-notification ${type}`;
    
    // 根據類型設置圖標
    let icon = 'bi-check-circle-fill';
    if (type === 'warning') {
        icon = 'bi-exclamation-triangle-fill';
    } else if (type === 'info') {
        icon = 'bi-info-circle-fill';
    }
    
    toast.innerHTML = `
        <i class="bi ${icon} toast-icon"></i>
        <span class="toast-message">${message}</span>
    `;
    
    // 添加到容器
    container.appendChild(toast);
    
    // 3秒後自動移除
    setTimeout(() => {
        if (toast.parentNode) {
            toast.parentNode.removeChild(toast);
        }
    }, 3000);
}

// 移除單個已選套票（預約用）
function removeAppointmentSelectedPackage(packageId) {
    selectedOthersPackagesInAppointment = selectedOthersPackagesInAppointment.filter(pkg => pkg.id !== packageId);
    updateAppointmentSelectedPackagesDisplay();
    // 移除彈窗提示，避免卡住
    // showMessage('✅ 已移除套票', 'info');
    console.log('✅ 已移除套票');
}

function addAppointmentServiceForOthersPackage(packageName) {
    // ✅ 不清空，而是追加服務
    const serviceRows = document.querySelectorAll('[id^="serviceRow"]');
    
    // 找到第一個空的服務行
    let emptyRowFound = false;
    serviceRows.forEach(row => {
        if (!emptyRowFound) {
            const nameInput = row.querySelector('.service-name');
            if (nameInput && !nameInput.value.trim()) {
                nameInput.value = packageName;
                emptyRowFound = true;
            }
        }
    });
    
    // 如果沒有空行，觸發添加新服務行
    if (!emptyRowFound) {
        const addServiceBtn = document.getElementById('addServiceBtn');
        if (addServiceBtn) {
            addServiceBtn.click();
            // 等待新行創建後填充
            setTimeout(() => {
                const allRows = document.querySelectorAll('[id^="serviceRow"]');
                const lastRow = allRows[allRows.length - 1];
                if (lastRow) {
                    const nameInput = lastRow.querySelector('.service-name');
                    if (nameInput) {
                        nameInput.value = packageName;
                    }
                }
            }, 100);
        }
    }
    
    console.log('✅ 已自動填充套票服務:', packageName);
}

function clearAppointmentServices() {
    // 清空所有服務行
    const serviceRows = document.querySelectorAll('[id^="serviceRow"]');
    serviceRows.forEach((row, index) => {
        if (index === 0) {
            // 保留第一行但清空內容
            row.querySelector('.service-search').value = '';
            row.querySelector('.service-name').value = '';
            row.querySelector('.service-price').value = '';
            row.querySelector('.service-id').value = '';
        } else {
            // 移除其他行
            row.remove();
        }
    });
}

// 初始化负责员工多选功能
function initializeAppointmentStaffSelection() {
    console.log('初始化负责员工多选功能');
    
    const staffContainer = document.getElementById('appointmentStaffContainer');
    if (!staffContainer) return;
    
    let staffIndexCounter = 0;
    
    // 绑定第一个员工搜索框
    bindStaffSearchForIndex(0);
    
    // "增加一个负责员工"按钮事件
    const addStaffBtn = document.getElementById('addStaffBtn');
    if (addStaffBtn) {
        addStaffBtn.addEventListener('click', function() {
            staffIndexCounter++;
            const newIndex = staffIndexCounter;
            
            // 创建新的员工搜索行
            const newStaffRow = document.createElement('div');
            newStaffRow.className = 'position-relative mb-2';
            newStaffRow.setAttribute('data-staff-index', newIndex);
            newStaffRow.innerHTML = `
                <div class="input-group">
                    <input
                        type="text"
                        class="form-control appointment-staff-search"
                        placeholder="請輸入員工編號或名稱搜尋"
                        autocomplete="off"
                        data-index="${newIndex}"
                    />
                    <button
                        class="btn btn-outline-danger remove-staff-btn"
                        type="button"
                        data-index="${newIndex}"
                    >
                        <i class="bi bi-trash"></i> 移除
                    </button>
                </div>
            `;
            
            // 创建搜索结果容器
            const resultContainer = document.createElement('div');
            resultContainer.className = 'list-group position-absolute w-100 member-search-result appointment-staff-search-result';
            resultContainer.style.cssText = 'z-index: 9999; display: none; max-width: 400px; top: 100%; left: 0;';
            resultContainer.setAttribute('data-index', newIndex);
            
            // 创建隐藏字段
            const hiddenIdInput = document.createElement('input');
            hiddenIdInput.type = 'hidden';
            hiddenIdInput.className = 'appointment-staff-id';
            hiddenIdInput.name = 'staff_ids[]';
            hiddenIdInput.setAttribute('data-index', newIndex);
            
            const hiddenNameInput = document.createElement('input');
            hiddenNameInput.type = 'hidden';
            hiddenNameInput.className = 'appointment-staff-name';
            hiddenNameInput.name = 'staff_names[]';
            hiddenNameInput.setAttribute('data-index', newIndex);
            
            // 将结果容器插入到position-relative容器内部（用于正确定位）
            staffContainer.appendChild(newStaffRow);
            // 结果容器应该添加到position-relative容器内部
            newStaffRow.appendChild(resultContainer);
            staffContainer.appendChild(hiddenIdInput);
            staffContainer.appendChild(hiddenNameInput);
            
            // 更新所有行的移除按钮显示状态
            updateRemoveStaffButtons();
            
            // 绑定新行的搜索功能
            bindStaffSearchForIndex(newIndex);
            
            // 绑定移除按钮
            const removeBtn = newStaffRow.querySelector('.remove-staff-btn');
            if (removeBtn) {
                removeBtn.addEventListener('click', function() {
                    removeStaffRow(newIndex);
                });
            }
        });
    }
    
    // 更新移除按钮显示状态（至少保留第一个）
    function updateRemoveStaffButtons() {
        const staffRows = staffContainer.querySelectorAll('[data-staff-index]');
        staffRows.forEach((row, index) => {
            const removeBtn = row.querySelector('.remove-staff-btn');
            if (removeBtn) {
                removeBtn.style.display = staffRows.length > 1 ? 'block' : 'none';
            }
        });
    }
    
    // 移除员工行
    function removeStaffRow(index) {
        const row = staffContainer.querySelector(`[data-staff-index="${index}"]`);
        const resultContainer = staffContainer.querySelector(`.appointment-staff-search-result[data-index="${index}"]`);
        const hiddenIdInput = staffContainer.querySelector(`.appointment-staff-id[data-index="${index}"]`);
        const hiddenNameInput = staffContainer.querySelector(`.appointment-staff-name[data-index="${index}"]`);
        
        if (row) row.remove();
        if (resultContainer) resultContainer.remove();
        if (hiddenIdInput) hiddenIdInput.remove();
        if (hiddenNameInput) hiddenNameInput.remove();
        
        updateRemoveStaffButtons();
    }
    
    // 绑定特定索引的员工搜索（输入时自动搜索，无需搜索按钮）
    function bindStaffSearchForIndex(index) {
        const searchInput = staffContainer.querySelector(`.appointment-staff-search[data-index="${index}"]`);
        const resultContainer = staffContainer.querySelector(`.appointment-staff-search-result[data-index="${index}"]`);
        
        if (!searchInput || !resultContainer) return;
        
        // 输入事件 - 自动搜索（与介绍人搜索一致）
        searchInput.addEventListener('input', function() {
            const keyword = searchInput.value.trim();
            if (keyword.length >= 1) {
                searchStaffForAppointment(keyword, resultContainer, index);
            } else {
                resultContainer.style.display = 'none';
            }
        });
        
        // 获得焦点时，如果有输入内容，显示搜索结果
        searchInput.addEventListener('focus', function() {
            const keyword = searchInput.value.trim();
            if (keyword.length >= 1) {
                searchStaffForAppointment(keyword, resultContainer, index);
            }
        });
        
        // 点击外部时隐藏搜索结果
        document.addEventListener('click', function(event) {
            if (
                !searchInput.contains(event.target) &&
                !resultContainer.contains(event.target)
            ) {
                resultContainer.style.display = 'none';
            }
        });
    }
    
    // 搜索员工（只搜索consult職位）- 支持模糊搜索
    function searchStaffForAppointment(keyword, resultContainer, index) {
        console.log('🔍 搜索consult，关键词:', keyword);
        // 只搜索consult職位的員工（支持模糊搜索）
        const url = keyword 
            ? `/api/staff/search_by_position?position=consult&keyword=${encodeURIComponent(keyword)}`
            : `/api/staff/search_by_position?position=consult`;
        
        fetch(url)
            .then(res => {
                if (!res.ok) {
                    throw new Error(`HTTP错误: ${res.status}`);
                }
                return res.json();
            })
            .then(data => {
                console.log('📥 consult搜索结果:', data);
                if (data.success) {
                    const staffList = data.data || [];
                    console.log(`✅ 找到 ${staffList.length} 个consult`);
                    if (staffList.length > 0) {
                        displayStaffSearchResults(staffList, resultContainer, index);
                    } else {
                        // 如果没有consult，显示提示信息
                        resultContainer.innerHTML = `
                            <div class="list-group-item text-warning">
                                <i class="bi bi-exclamation-triangle"></i> 暫無consult職位的員工
                                <br><small>請前往「員工管理」頁面添加consult職位的員工，並確保員工的職位欄位已設置為「consult」</small>
                            </div>
                        `;
                        resultContainer.style.display = 'block';
                    }
                } else {
                    // API返回失败
                    resultContainer.innerHTML = `
                        <div class="list-group-item text-danger">
                            <i class="bi bi-exclamation-circle"></i> 搜索失败
                            <br><small>${data.error || '未知错误'}</small>
                        </div>
                    `;
                    resultContainer.style.display = 'block';
                }
            })
            .catch(error => {
                console.error('❌ 搜尋consult員工失敗:', error);
                resultContainer.innerHTML = '<div class="list-group-item text-danger"><i class="bi bi-exclamation-circle"></i> 搜尋失敗: ' + error.message + '</div>';
                resultContainer.style.display = 'block';
            });
    }
    
    // 显示员工搜索结果
    function displayStaffSearchResults(staffList, container, index) {
        container.innerHTML = '';
        staffList.forEach(staff => {
            const item = document.createElement('div');
            item.className = 'list-group-item list-group-item-action';
            item.innerHTML = `
                <div>
                    <strong>${staff.name_zh || staff.nameZh || ''}</strong>
                    ${staff.staff_code ? `<br><small class="text-muted">編號: ${staff.staff_code}</small>` : ''}
                </div>
            `;
            
            item.addEventListener('click', function() {
                selectStaffForAppointment(staff.id, staff.name_zh || staff.nameZh || staff.staff_code || '', index);
            });
            
            container.appendChild(item);
        });
        container.style.display = 'block';
    }
    
    // 选择员工
    function selectStaffForAppointment(staffId, staffName, index) {
        const searchInput = staffContainer.querySelector(`.appointment-staff-search[data-index="${index}"]`);
        const hiddenIdInput = staffContainer.querySelector(`.appointment-staff-id[data-index="${index}"]`);
        const hiddenNameInput = staffContainer.querySelector(`.appointment-staff-name[data-index="${index}"]`);
        const resultContainer = staffContainer.querySelector(`.appointment-staff-search-result[data-index="${index}"]`);
        
        if (searchInput) {
            searchInput.value = staffName;
        }
        if (hiddenIdInput) {
            hiddenIdInput.value = staffId;
        }
        if (hiddenNameInput) {
            hiddenNameInput.value = staffName;
        }
        if (resultContainer) {
            resultContainer.style.display = 'none';
        }
        
        console.log(`已選擇員工 ${index}:`, { staffId, staffName });
    }
}

// 获取所有已选择的负责员工
function getSelectedStaffForAppointment() {
    const staffIds = [];
    const staffNames = [];
    
    const hiddenIdInputs = document.querySelectorAll('.appointment-staff-id');
    const hiddenNameInputs = document.querySelectorAll('.appointment-staff-name');
    
    hiddenIdInputs.forEach(input => {
        if (input.value) {
            staffIds.push(parseInt(input.value));
        }
    });
    
    hiddenNameInputs.forEach(input => {
        if (input.value) {
            staffNames.push(input.value);
        }
    });
    
    return { staffIds, staffNames };
}

// 收集负责员工数据（用于表单提交）
function collectStaffDataForAppointment() {
    const staffData = {
        staff_ids: [],
        staff_names: []
    };
    
    const hiddenIdInputs = document.querySelectorAll('.appointment-staff-id');
    const hiddenNameInputs = document.querySelectorAll('.appointment-staff-name');
    
    // 确保两个数组长度一致
    const maxLength = Math.max(hiddenIdInputs.length, hiddenNameInputs.length);
    
    for (let i = 0; i < maxLength; i++) {
        const idInput = hiddenIdInputs[i];
        const nameInput = hiddenNameInputs[i];
        
        if (idInput && idInput.value) {
            staffData.staff_ids.push(idInput.value);
            staffData.staff_names.push(nameInput && nameInput.value ? nameInput.value : '');
        }
    }
    
    return staffData;
}

// 页面加载时初始化
document.addEventListener('DOMContentLoaded', function() {
    console.log('页面加载完成，初始化预约Modal');
    initializeAppointmentModal();
    initializeAppointmentMemberSearch();
    // ✅ 预约时不再支持使用他人套票，用户需要在开单时手动选择
    // initializeAppointmentOthersPackageFeature();
    initializeAppointmentStaffSelection(); // ✅ 初始化负责员工多选功能
}); 

let referrerSearchTimeout = null;

function initializeReferrerNameSearch() {
    // 只在newAppointmentModal内查找输入框（避免找到其他页面的输入框）
    const modal = document.getElementById('newAppointmentModal');
    if (!modal) {
        console.warn('⚠️ 找不到newAppointmentModal，跳过介绍人搜索初始化');
        return;
    }
    
    // 只在Modal内查找输入框（优先通过ID查找，确保找到正确的输入框）
    let referrerInput = modal.querySelector('#referrerNameInput');
    let referrerResult = modal.querySelector('#referrerNameSearchResult');
    
    console.log('🔍 初始化介绍人搜索功能（Modal内）:', {
        modal: !!modal,
        referrerInput: !!referrerInput,
        referrerResult: !!referrerResult,
        inputId: referrerInput ? referrerInput.id : 'null',
        inputName: referrerInput ? referrerInput.name : 'null'
    });
    
    if (!referrerInput || !referrerResult) {
        console.warn('⚠️ Modal内找不到介绍人搜索输入框或结果容器，尝试延迟初始化');
        // 延迟初始化，可能Modal还没有完全加载
        setTimeout(() => {
            initializeReferrerNameSearch();
        }, 300);
        return;
    }

    // 验证找到的是正确的输入框（应该是referrerNameInput）
    if (referrerInput.id !== 'referrerNameInput') {
        console.warn('⚠️ 找到的输入框ID不正确:', referrerInput.id, '，应该是referrerNameInput');
        return;
    }

    // 如果已经初始化过，清除标记以便重新绑定（每次Modal打开都要重新绑定）
    if (referrerInput._referrerSearchInitialized) {
        console.log('⚠️ 介绍人搜索已初始化，清除标记以便重新绑定');
        referrerInput._referrerSearchInitialized = false;
    }

    const hideReferrerResult = () => {
        referrerResult.style.display = 'none';
        referrerResult.innerHTML = '';
    };

    const renderReferrerResults = (staffList) => {
        if (!staffList || staffList.length === 0) {
            // 检查输入框是否有值，如果有值但搜索不到，可能是手动输入的值
            const currentValue = referrerInput.value.trim();
            if (currentValue) {
                // 如果输入框有值但搜索不到，允许保留该值（可能是手动输入或已存在的值）
                referrerResult.innerHTML =
                    '<div class="list-group-item text-info"><i class="bi bi-info-circle"></i> 未找到source職位的員工<br><small>如果該source已存在，您可以保留當前輸入的值</small></div>';
            } else {
                referrerResult.innerHTML =
                    '<div class="list-group-item text-warning"><i class="bi bi-exclamation-triangle"></i> 暫無source職位的員工<br><small>請前往「員工管理」頁面添加員工，並確保員工的職位欄位為「source」</small></div>';
            }
            referrerResult.style.display = 'block';
            return;
        }

        const items = staffList.slice(0, 20).map((staff) => {
            const nameZh = staff.name_zh || '';
            const nameEn = staff.name_en || '';
            const staffCode = staff.staff_code || '';
            // 介绍人只显示姓名，不显示编号
            const displayName = nameZh || nameEn || '';
            // 存储完整信息（包含编号）用于搜索匹配，但显示时只用姓名
            const fullInfo = `${staffCode ? staffCode + ' ' : ''}${nameZh || nameEn}`.trim();
            return `
                <button type="button"
                        class="list-group-item list-group-item-action"
                        data-name="${displayName.replace(/"/g, '&quot;')}"
                        data-full="${fullInfo.replace(/"/g, '&quot;')}">
                    <div>${displayName || staffCode}</div>
                    ${
                        nameEn && nameZh
                            ? `<small class="text-muted">${nameEn}</small>`
                            : staffCode
                            ? `<small class="text-muted">編號: ${staffCode}</small>`
                            : ''
                    }
                </button>
            `;
        });

        referrerResult.innerHTML = items.join('');
        referrerResult.style.display = 'block';
        
        // 确保结果容器在最上层
        referrerResult.style.zIndex = '1050';
        referrerResult.style.position = 'absolute';
    };

    const fetchReferrerSuggestions = (keyword) => {
        // 搜索所有包含Sales或sales職位的員工（支持模糊搜索）
        // 后端API会搜索position=source的职位
        // 确保keyword参数正确传递，即使只有一个字符也要搜索
        const searchKeyword = keyword ? keyword.trim() : '';
        const url = searchKeyword
            ? `/api/staff/search_by_position?position=source&keyword=${encodeURIComponent(searchKeyword)}`
            : `/api/staff/search_by_position?position=source`;
        
        console.log('🔍 [介绍人] 开始搜索source职位 - 关键词:', searchKeyword, 'URL:', url);
        
        // 显示搜索中提示
        referrerResult.innerHTML = '<div class="list-group-item text-muted"><i class="bi bi-hourglass-split"></i> 搜索中...</div>';
        referrerResult.style.display = 'block';
        
        fetch(url)
            .then((res) => {
                console.log('📡 [介绍人] API响应状态:', res.status);
                if (!res.ok) {
                    throw new Error(`HTTP错误: ${res.status}`);
                }
                return res.json();
            })
            .then((data) => {
                console.log('📥 [介绍人] 搜索结果数据:', data);
                if (data.success) {
                    // 检查data字段
                    const staffList = data.data || data.staff || [];
                    console.log(`✅ [介绍人] 找到 ${staffList.length} 个匹配的员工`);
                    renderReferrerResults(staffList);
                } else {
                    console.warn('⚠️ [介绍人] 搜索返回失败:', data);
                    // 搜索失败时也显示提示
                    referrerResult.innerHTML =
                        '<div class="list-group-item text-danger"><i class="bi bi-exclamation-circle"></i> 搜索失败<br><small>' + (data.error || '未知错误') + '</small></div>';
                    referrerResult.style.display = 'block';
                }
            })
            .catch((error) => {
                console.error('❌ [介绍人] 搜索时发生错误:', error);
                referrerResult.innerHTML =
                    '<div class="list-group-item text-danger"><i class="bi bi-exclamation-circle"></i> 搜尋失敗: ' + error.message + '</div>';
                referrerResult.style.display = 'block';
            });
    };

    // 搜索函数（与顾问搜索保持一致）
    const performSearch = (keyword) => {
        const searchKeyword = keyword !== undefined ? keyword.trim() : referrerInput.value.trim();
        console.log('🔍 执行介绍人搜索，关键词:', searchKeyword);
        
        if (searchKeyword.length >= 1) {
            fetchReferrerSuggestions(searchKeyword);
        } else {
            // 如果为空，隐藏结果
            hideReferrerResult();
        }
    };
    
    // 输入时实时搜索（支持模糊搜索）- 与顾问搜索完全一致
    referrerInput.addEventListener('input', function() {
        const keyword = referrerInput.value.trim();
        console.log('📝 [介绍人] 输入事件触发，关键词:', keyword);
        if (keyword.length >= 1) {
            fetchReferrerSuggestions(keyword);
        } else {
            hideReferrerResult();
        }
    });
    
    // 获得焦点时，如果有输入内容，显示搜索结果（与顾问搜索一致）
    referrerInput.addEventListener('focus', function() {
        const keyword = referrerInput.value.trim();
        console.log('👆 [介绍人] 获得焦点，当前值:', keyword);
        if (keyword.length >= 1) {
            fetchReferrerSuggestions(keyword);
        }
    });
    
    // 点击外部时隐藏搜索结果（与顾问搜索一致）
    document.addEventListener('click', function(event) {
        if (
            !referrerInput.contains(event.target) &&
            !referrerResult.contains(event.target)
        ) {
            hideReferrerResult();
        }
    });

    // 点击搜索结果项时填充输入框（只填充姓名，不包含编号）
    referrerResult.addEventListener('click', function(event) {
        const button = event.target.closest('button[data-name]');
        if (!button) return;
        // 只使用姓名，不包含编号
        const selectedName = button.getAttribute('data-name') || '';
        referrerInput.value = selectedName.trim();
        hideReferrerResult();
    });
    
    // 标记为已初始化
    referrerInput._referrerSearchInitialized = true;
    console.log('✅ 介绍人搜索功能初始化完成');
    console.log('✅ 输入框元素:', referrerInput);
    console.log('✅ 结果容器元素:', referrerResult);
    
}