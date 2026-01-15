// 等候區 JavaScript 文件
let allWaitingAppointments = [];
let filteredWaitingAppointments = [];
let autoRefreshInterval = null; // 自動刷新計時器

// 初始化等候區
document.addEventListener('DOMContentLoaded', function() {
    console.log('等候區頁面初始化');
    loadWaitingAppointments();
    setupEventListeners();
    loadStores();
    
    // ✅ 啟動自動刷新（每30秒刷新一次等候區數據）
    autoRefreshInterval = setInterval(() => {
        console.log('自動刷新等候區數據...');
        loadWaitingAppointments();
    }, 30000); // 30秒 = 30000毫秒
    
    console.log('✅ 已啟動自動刷新（每30秒）');
});

// 頁面卸載時清除自動刷新
window.addEventListener('beforeunload', function() {
    if (autoRefreshInterval) {
        clearInterval(autoRefreshInterval);
        console.log('已清除自動刷新計時器');
    }
});

// 設置事件監聽器
function setupEventListeners() {
    // 篩選按鈕
    document.getElementById('searchBtn').addEventListener('click', filterWaitingAppointments);
    document.getElementById('resetBtn').addEventListener('click', resetFilters);
    
    // 開單處理按鈕 - 批量处理功能保留
    document.getElementById('processToBillingBtn').addEventListener('click', openProcessToBillingModal);
    
    // 匯出按鈕
    document.getElementById('exportWaitingAreaBtn').addEventListener('click', exportWaitingArea);
}

// 載入等候區預約數據
function loadWaitingAppointments() {
    console.log('載入等候區預約數據');
    
    // ✅ 只显示今天（00:00为界限）"到達"状态的预约
    // 不传递日期参数，让后端使用服务器时间（date("now")），避免客户端和服务器时区不一致
    // 后端会自动使用服务器时间的今天
    fetch(`/api/appointments?status=到達&source=waiting_area`)
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                allWaitingAppointments = data.appointments || data.data || [];
                console.log('等候區預約數據載入成功:', allWaitingAppointments.length);
                console.log('等候區預約數據:', allWaitingAppointments);
                
                // 調試：檢查第一個預約的服務名稱字段和顧問字段
                if (allWaitingAppointments.length > 0) {
                    const firstAppointment = allWaitingAppointments[0];
                    console.log('第一個預約的所有字段:', {
                        id: firstAppointment.id,
                        customer_name: firstAppointment.customer_name,
                        service_name: firstAppointment.service_name,
                        service_names_display: firstAppointment.service_names_display,
                        staff_name: firstAppointment.staff_name,
                        staff_names_display: firstAppointment.staff_names_display,
                        staff_id: firstAppointment.staff_id,
                        staff_ids: firstAppointment.staff_ids,
                        allFields: Object.keys(firstAppointment)
                    });
                }
                
                displayWaitingAppointments(allWaitingAppointments);
                
                // 调试：检查打印按钮是否存在
                setTimeout(() => {
                    const printButtons = document.querySelectorAll('.debug-print-btn');
                    console.log('调试：找到的打印按钮数量:', printButtons.length);
                    printButtons.forEach((btn, index) => {
                        console.log(`调试：打印按钮 ${index + 1} 样式:`, {
                            display: window.getComputedStyle(btn).display,
                            visibility: window.getComputedStyle(btn).visibility,
                            opacity: window.getComputedStyle(btn).opacity,
                            classList: btn.className,
                            parentDisplay: btn.parentElement ? window.getComputedStyle(btn.parentElement).display : '无父元素'
                        });
                    });
                }, 1000);
            } else {
                console.error('載入等候區預約數據失敗:', data.error || data.message);
                showMessage('載入等候區預約數據失敗: ' + (data.error || data.message || '未知錯誤'), 'error');
            }
        })
        .catch(error => {
            console.error('載入等候區預約數據錯誤:', error);
            showMessage('載入等候區預約數據錯誤: ' + (error.message || '未知錯誤'), 'error');
        });
}

// 從等候區打印標籤
function logWaitingAreaPrint(appointmentId, payload) {
    if (!appointmentId) return;
    fetch(`/api/appointments/${appointmentId}/print_logs`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            print_type: 'waiting_area_label',
            payload
        })
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            console.log('打印紀錄已保存:', data);
            showMessage('打印紀錄已保存', 'success');
        } else {
            console.warn('保存打印紀錄失敗:', data.error);
            showMessage(data.error || '保存打印紀錄失敗', 'warning');
        }
    })
    .catch(err => {
        console.error('保存打印紀錄發生錯誤:', err);
        showMessage(err.message || '保存打印紀錄發生錯誤', 'warning');
    });
}
window.__logWaitingAreaPrint = logWaitingAreaPrint;

// 打開體檢頁面 (bodycheck2.html)
function openBodyCheck2(appointmentId) {
    console.log('打開體檢頁面:', appointmentId);
    
    // 獲取預約信息
    fetch(`/api/appointments/${appointmentId}`)
        .then(response => response.json())
        .then(data => {
            if (data.success && data.data) {
                const appointment = data.data;
                
                // 提取所需參數
                const hkid = appointment.id_number || appointment.member_id_number || '';
                
                // 姓名：優先使用英文名，如果沒有則使用中文名
                const nameEn = appointment.name_en || appointment.customer_name_en || appointment.member_name_en || '';
                const nameZh = appointment.customer_name || '';
                const name = nameEn || nameZh || '';
                
                // 檢查日期：使用預約日期，格式為 YYYY-MM-DD
                let examDate = '';
                if (appointment.appointment_date) {
                    try {
                        const date = new Date(appointment.appointment_date);
                        if (!isNaN(date.getTime())) {
                            examDate = date.toISOString().split('T')[0]; // YYYY-MM-DD
                        }
                    } catch (e) {
                        console.error('解析日期失敗:', e);
                    }
                }
                // 如果沒有預約日期，使用今天
                if (!examDate) {
                    const today = new Date();
                    examDate = today.toISOString().split('T')[0];
                }
                
                // 參考編號：使用參考號碼或生成一個
                let reference = '';
                if (appointment.reference_number) {
                    reference = appointment.reference_number;
                } else {
                    // 生成參考編號（與打印標籤保持一致）
                    const storeName = appointment.store_name || '';
                    const storeNameToCode = {
                        '荃灣': 'TW', '尖沙咀': 'TST', '佐敦': 'JD', '中環': 'CT',
                        'Tsuen Wan': 'TW', 'Tsim Sha Tsui': 'TST', 'Jordan': 'JD', 'Central': 'CT'
                    };
                    const storeCode = storeNameToCode[storeName] || 'X';
                    const today = new Date();
                    const yearMonth = `${today.getFullYear()}${String(today.getMonth() + 1).padStart(2, '0')}`;
                    const refNumber = appointment.id ? String(appointment.id).padStart(5, '0') : '00001';
                    reference = `${storeCode}-${yearMonth}-${refNumber}`;
                }
                
                // 性別：轉換為 M 或 F
                let sex = '';
                const gender = String(appointment.gender || '').trim();
                if (gender === 'M' || gender === '男' || gender === 'Male' || gender === 'male') {
                    sex = 'M';
                } else if (gender === 'F' || gender === '女' || gender === 'Female' || gender === 'female') {
                    sex = 'F';
                }
                
                // 年齡：根據生日計算，如果沒有則使用提供的年齡
                let age = '';
                if (appointment.birthday || appointment.member_birthday) {
                    try {
                        const birthday = new Date(appointment.birthday || appointment.member_birthday);
                        const today = new Date();
                        let calculatedAge = today.getFullYear() - birthday.getFullYear();
                        const monthDiff = today.getMonth() - birthday.getMonth();
                        if (monthDiff < 0 || (monthDiff === 0 && today.getDate() < birthday.getDate())) {
                            calculatedAge--;
                        }
                        age = String(calculatedAge >= 0 ? calculatedAge : 0);
                    } catch (e) {
                        console.error('計算年齡失敗:', e);
                    }
                }
                // 如果沒有計算出年齡，嘗試從年齡字段獲取
                if (!age && appointment.age) {
                    age = String(appointment.age);
                }
                
                // 構建 URL 參數
                const params = new URLSearchParams();
                if (hkid && hkid !== 'N/A') params.append('HKID', hkid);
                if (name) params.append('Name', name);
                if (examDate) params.append('ExamDate', examDate);
                if (reference) params.append('Reference', reference);
                if (sex) params.append('Sex', sex);
                if (age) params.append('Age', age);
                
                // 打開 bodycheck2.html 頁面
                const url = `/bodycheck2.html?${params.toString()}`;
                console.log('🔗 打開體檢頁面 URL:', url, { hkid, name, examDate, reference, sex, age });
                window.open(url, '_blank');
            } else {
                console.error('獲取預約信息失敗:', data);
                alert(`無法獲取預約信息: ${data.error || data.message || '未知錯誤'}`);
            }
        })
        .catch(error => {
            console.error('獲取預約信息失敗:', error);
            alert(`獲取預約信息失敗: ${error.message}`);
        });
}

function printLabelFromWaiting(appointmentId) {
    console.log('從等候區打印標籤:', appointmentId);
    
    // 獲取預約信息
    fetch(`/api/appointments/${appointmentId}`)
        .then(response => response.json())
        .then(data => {
            console.log('API返回數據:', data);
            if (data.success && data.data) {
                const appointment = data.data;
                
                // 调试输出
                console.log('預約詳細數據:');
                console.log('- 服務名稱:', appointment.service_name);
                console.log('- 多服務:', appointment.services);
                console.log('- 房間名稱:', appointment.room_name);
                console.log('- 員工名稱:', appointment.staff_name);
                console.log('- 多員工顯示:', appointment.staff_names_display);
                console.log('- 備註:', appointment.notes);
                
                // 内置服务码映射表（基于 eplus product and code.csv）
                const serviceCodeMap = {
                    "BBC (包一項超聲波及大小便)": "30MLT",
                    "EPH (包一項超聲波及大小便)": "BXT",
                    "EPH2.0 (包一項超聲波及大小便)": "BXT2.0",
                    "EPH2.0 氫 (包一項超聲波及大小便)": "CXT",
                    "E+1 (包一項癌指&一項超聲波&大小便)": "E+1 癌指",
                    "E+2 (包一癌指&10年&一項超聲波&大小便）": "E+2 10Y 癌指",
                    "乳你同行": "USBR USPV PS",
                    "乳你同行2.0": "BXT USBR USPV PS",
                    "守護女性專屬": "BXT USBR USPV PS",
                    "守護男性專屬": "BXT USLV USGB USKD USPS CEA",
                    "全面身體檢查 (包大小便) (只限TST )": "BXT ECG USWA",
                    "白金 (Premium) (包大小便) （男）": "BXT LFT RFT CK HPYS CXR ECG USWA AFP CEA CA199 PSA",
                    "白金 (Premium) (包大小便) （女）": "BXT LFT RFT CK HPYS CXR ECG USWA AFP CEA CA199 CA125 CA153 PS",
                    "至尊全面男士檢查 (包大小便)": "30MLT MLC7",
                    "Pad X + 守護女性 (+2188)": "BXT USBR USPV CA125",
                    "Pad X (+1788)": "USBR USPV",
                    "DXT (包一項癌指 & 10年 & 一項超聲波 & 大小便)": "DXT 10Y 癌指",
                    "FXT (包10年 & 一項超聲波 & 大小便)": "FXT 10Y",
                    "女士全面檢測 (包大小便)": "30MLT USPV PS",
                    "男士全面 (包大小便)": "30MLT USPSBD",
                    "男士全面 (HKTVMALL)": "30MLT USPSBD CXR",
                    "PLAN B （只包小便)）（滙豐）（不需收信）": "F1 CXR (沒有大便 & 超聲波) 癌指(5項)",
                    "TMKT": "TMKT 10Y 癌指",
                    "致敏源": "ALEX2",
                    "FB1980 （包大小便）": "FB1980 USWA",
                    "MSC（包一項超聲波 大小便）": "MSC",
                    "CP01（包大小便）收799": "CP01 ECG",
                    "CC01（包一癌指& 一項超聲波 / CXR &大小便）收980": "CC01（乳房, 甲狀腺, 男士盆腔, 女士盆腔 為一項可選）",
                    "CC03（包兩癌指& 兩項超聲波 / CXR &大小便）收2580": "CC03（乳房, 甲狀腺, 男士盆腔, 女士盆腔 為一項可選）",
                    "CC04（包一項超聲波 大小便）收5500 男士": "CC04（乳房, 甲狀腺, 男士盆腔, 女士盆腔 為一項可選），男士: USUA CXR AFP CA199 CEA PSA UBT",
                    "CC04（包一項超聲波 大小便）收5500 女士": "CC04（乳房, 甲狀腺, 男士盆腔, 女士盆腔 為一項可選），女士: USUA CXR AFP CEA CA199 CA125 CA153 PS",
                    "MOS00（只抽血 &BMI）無大小便 收199": "MOS00",
                    "MOS02（包一項超聲波 & 大小便）收2580": "MOS02 ECG",
                    "愛自己愛家人（包一項超聲波 & 肺片）": "30MLT CXR",
                    "肝功能": "LFT",
                    "腎功能": "RFT",
                    "糖化血色素": "HBA1C",
                    "乙型肝炎表面抗原": "HBSAG",
                    "乙型肝炎表面抗體": "HBSAB",
                    "乙型肝炎表面抗原抗體": "HBS",
                    "乙型肝炎病毒量": "HBV DNA",
                    "地中海貧血": "ANE",
                    "骨質密度（血）": "BS",
                    "中風風險": "D-Dimer",
                    "血型": "ABO",
                    "心臟功能全套": "LDH/CK/CKMB",
                    "胎兒男女性別": "BGC",
                    "荷爾蒙全套": "AMH/TESTO/E2/PG/FSH",
                    "B型肝炎病毒表面抗體": "Anti-HBs",
                    "幽門螺旋菌（血）": "HPYLOR",
                    "幽門螺旋菌（大便）": "HPYS",
                    "幽門螺旋菌（吹氣）": "UBT",
                    "婚前檢查": "PNAS2",
                    "甲狀腺蛋白球": "Thyroglobulin",
                    "血糖": "Fasting Glucose",
                    "尿酸": "Uric Acid",
                    "尿": "UR",
                    "肝癌": "AFP",
                    "大腸癌\"食道癌\"": "CEA",
                    "鼻咽癌": "EBV",
                    "胃癌": "CA724",
                    "胰臟癌": "CA199",
                    "卵巢癌": "CA125",
                    "乳癌": "CA153",
                    "肺癌": "NSE",
                    "前列腺癌": "PSA",
                    "甲狀腺全套": "T3 T4 TSH",
                    "精液": "SEMEN",
                    "梅毒": "肝功能",
                    "愛滋病": "HIV",
                    "淋病抗原": "GCFT",
                    "疱疹病毒抗原": "GCFT",
                    "鈣": "Calcium",
                    "磷": "PO4",
                    "維他命D": "VD",
                    "心臟超聲波": "USHT",
                    "膽固醇(空腹)": "Lipid",
                    "柏氏抹片": "PS",
                    "肺片": "CXR",
                    "腸道細菌測試": "P-GUT TEST",
                    "LIVER SCAN": "LVS",
                    "乙肝DNA定量": "HBVDNA HBEAG",
                    "尿酸": "UA",
                    "甲型乙炎抗體": "HAV",
                    "丙型乙炎抗體": "HCV",
                    "男女性別": "FGT",
                    "親子鑑定": "Parental Check"
                };
                
                // 根据服务名称查找服务码（增强模糊匹配）
                function getServiceCodeFromMap(serviceName) {
                    if (!serviceName) return '';
                    
                    const name = String(serviceName).trim();
                    
                    // 1. 精确匹配
                    if (serviceCodeMap[name]) {
                        return serviceCodeMap[name].trim();
                    }
                    
                    // 2. 去除空格和特殊字符后匹配
                    const normalizedName = name.replace(/\s+/g, '').replace(/[()（）]/g, '');
                    for (const [key, code] of Object.entries(serviceCodeMap)) {
                        const normalizedKey = key.replace(/\s+/g, '').replace(/[()（）]/g, '');
                        if (normalizedName === normalizedKey) {
                            return code.trim();
                        }
                    }
                    
                    // 3. 包含匹配（双向）
                    for (const [key, code] of Object.entries(serviceCodeMap)) {
                        if (name.includes(key) || key.includes(name)) {
                            return code.trim();
                        }
                    }
                    
                    // 4. 部分匹配（关键词匹配）
                    // 提取服务名称中的关键词
                    const keywords = name.split(/[（()）\s]+/).filter(k => k.length > 1);
                    let bestMatch = '';
                    let maxMatchLength = 0;
                    
                    for (const [key, code] of Object.entries(serviceCodeMap)) {
                        for (const keyword of keywords) {
                            if (key.includes(keyword) && keyword.length > maxMatchLength) {
                                maxMatchLength = keyword.length;
                                bestMatch = code.trim();
                            }
                        }
                    }
                    
                    if (bestMatch) {
                        return bestMatch;
                    }
                    
                    // 5. 模糊匹配（检查任何共同字符序列）
                    for (const [key, code] of Object.entries(serviceCodeMap)) {
                        // 检查是否有关键词重叠
                        const nameWords = name.split(/[\s（）()]+/).filter(w => w.length > 1);
                        const keyWords = key.split(/[\s（）()]+/).filter(w => w.length > 1);
                        
                        for (const nw of nameWords) {
                            for (const kw of keyWords) {
                                if (nw === kw || nw.includes(kw) || kw.includes(nw)) {
                                    return code.trim();
                                }
                            }
                        }
                    }
                    
                    return '';
                }
                
                // 处理服务码（支持多服务，用+连接）
                let serviceCodes = '';
                let serviceNameDisplay = ''; // 用于存储服务名称（当找不到服务码时使用）
                console.log('服务码调试 - appointment.services:', appointment.services);
                console.log('服务码调试 - services数量:', appointment.services ? appointment.services.length : 0);
                
                if (appointment.services && appointment.services.length > 0) {
                    const codes = [];
                    const serviceNames = []; // 收集服务名称
                    
                    // 遍历所有服务，提取每个服务的服务码
                    for (let i = 0; i < appointment.services.length; i++) {
                        const s = appointment.services[i];
                        console.log(`处理第${i+1}个服务:`, s);
                        
                        const serviceName = s.service_name || s.name || '';
                        if (serviceName) {
                            serviceNames.push(serviceName);
                        }
                        
                        // 优先使用数据库中的service_code
                        let code = s.service_code || s.code || '';
                        console.log(`  初始服务码:`, code);
                        
                        // 如果数据库中没有，从内置映射表查找
                        if (!code) {
                            code = getServiceCodeFromMap(serviceName);
                            console.log(`  从映射表查找服务码: "${serviceName}" -> "${code}"`);
                        }
                        
                        // 如果找到了服务码，添加到数组
                        if (code && code.trim()) {
                            codes.push(code.trim());
                            console.log(`  ✅ 添加服务码到数组:`, code.trim(), `(当前数组长度: ${codes.length})`);
                        } else {
                            console.log(`  ⚠️ 跳过空服务码 (code="${code}")`);
                        }
                    }
                    
                    // 用+连接多个服务码（注意：+前有空格，如 "BXT +USLV"）
                    if (codes.length > 0) {
                        serviceCodes = codes.join(' + ');
                        console.log('最终提取的服务码数组:', codes);
                        console.log('最终连接的服务码字符串:', serviceCodes);
                    } else {
                        // 如果没有找到服务码，使用服务名称
                        serviceNameDisplay = serviceNames.join(' / ') || appointment.service_names_display || appointment.service_name || '';
                        console.log('警告：没有找到任何服务码，使用服务名称:', serviceNameDisplay);
                    }
                } else {
                    // 如果没有services数组，尝试从service_name查找
                    if (appointment.service_name) {
                        const code = getServiceCodeFromMap(appointment.service_name);
                        if (code) {
                            serviceCodes = code;
                            console.log('从单个服务名称查找服务码:', appointment.service_name, '->', code);
                        } else {
                            // 如果找不到服务码，使用服务名称
                            serviceNameDisplay = appointment.service_name;
                            console.log('从单个服务名称找不到服务码，使用服务名称:', serviceNameDisplay);
                        }
                    } else {
                        // 尝试使用 service_names_display
                        serviceNameDisplay = appointment.service_names_display || '';
                        console.log('没有找到服务数据或服务数组为空，使用 service_names_display:', serviceNameDisplay);
                    }
                }
                
                // 格式化性别/年龄
                // 转换性别：男->M, 女->F
                let genderText = '';
                const gender = String(appointment.gender || '').trim();
                
                if (gender === 'M' || gender === '男' || gender === 'Male' || gender === 'male') {
                    genderText = 'M';
                } else if (gender === 'F' || gender === '女' || gender === 'Female' || gender === 'female') {
                    genderText = 'F';
                }
                
                console.log('性别转换调试:', {
                    rawGender: appointment.gender,
                    gender: gender,
                    genderText: genderText
                });
                
                // 计算年龄：根据birthday或member_birthday计算
                let ageText = '0';
                if (appointment.birthday || appointment.member_birthday) {
                    try {
                        const birthday = new Date(appointment.birthday || appointment.member_birthday);
                        const today = new Date();
                        let age = today.getFullYear() - birthday.getFullYear();
                        const monthDiff = today.getMonth() - birthday.getMonth();
                        if (monthDiff < 0 || (monthDiff === 0 && today.getDate() < birthday.getDate())) {
                            age--;
                        }
                        ageText = String(age >= 0 ? age : 0);
                        console.log('根据生日计算年龄:', appointment.birthday || appointment.member_birthday, '->', ageText);
                    } catch (e) {
                        console.error('计算年龄失败:', e);
                        ageText = '0';
                    }
                }
                
                // 格式为 "F/74"
                const genderAgeText = genderText ? `${genderText}/${ageText}` : '';
                
                console.log('性别年龄调试:', {
                    gender: appointment.gender,
                    birthday: appointment.birthday,
                    member_birthday: appointment.member_birthday,
                    genderText: genderText,
                    ageText: ageText,
                    genderAgeText: genderAgeText
                });
                
                // 格式化姓名（优先显示英文名，如果没有则显示中文名）
                const nameZh = appointment.customer_name || '';
                const nameEn = appointment.name_en || appointment.customer_name_en || appointment.member_name_en || '';
                // 优先显示英文名，如果没有英文名则显示中文名
                const nameDisplay = nameEn || nameZh || '';
                
                // 获取顾问名字（只显示名字，不显示编号）
                let advisorName = '';
                const staffDisplay = appointment.staff_names_display || appointment.staff_name || '';
                if (staffDisplay) {
                    // 移除编号，只保留名字部分
                    // 先移除常见的编号格式，如 "EMP004 名字" 或 "00002 名字"
                    advisorName = staffDisplay
                        .replace(/^[A-Z]{2,5}\d+\s+/, '') // 移除开头的编号如 "EMP004 "
                        .replace(/^\d{4,5}\s+/, '') // 移除开头的数字编号如 "00002 "
                        .replace(/\s*\([^)]*\)\s*/g, '') // 移除括号内容
                        .replace(/\s+[A-Z]{2,5}\d+\s*/g, ' ') // 移除中间的数字编号
                        .trim();
                    // 如果处理后的结果为空或只包含编号，尝试提取中文/英文名字
                    if (!advisorName || /^\d+$/.test(advisorName)) {
                        const parts = staffDisplay.split(/\s+/);
                        advisorName = parts.find(part => {
                            // 查找看起来像名字的部分（包含中文或英文名字）
                            return /[\u4e00-\u9fa5]/.test(part) || /^[A-Za-z]+/.test(part);
                        }) || '';
                    }
                }
                
                // 格式化今日日期：DD-MMM-YYYY (如 03-NOV-2025)
                const today = new Date();
                const months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
                const day = String(today.getDate()).padStart(2, "0");
                const month = months[today.getMonth()];
                const year = today.getFullYear();
                const formattedToday = `${day}-${month}-${year}`;
                
                // 生成參考號碼（只显示编号部分，不重复显示）
                // 根据分店名称映射到简称（与后端保持一致）
                const storeName = appointment.store_name || '';
                const storeId = appointment.store_id || '';
                
                // 香港分店簡稱映射表（與後端保持一致）
                const storeNameToCode = {
                    '荃灣': 'TW',
                    '尖沙咀': 'TST',
                    '佐敦': 'JD',
                    '中環': 'CT',
                    'Tsuen Wan': 'TW',
                    'Tsim Sha Tsui': 'TST',
                    'Jordan': 'JD',
                    'Central': 'CT'
                };
                
                let storeCode = 'X'; // 預設值
                
                // 優先使用分店名稱匹配
                if (storeName) {
                    const trimmedName = storeName.trim();
                    // 精確匹配
                    storeCode = storeNameToCode[trimmedName] || storeCode;
                    
                    // 如果精確匹配失敗，嘗試部分匹配
                    if (storeCode === 'X') {
                        for (const [key, code] of Object.entries(storeNameToCode)) {
                            if (trimmedName.includes(key) || key.includes(trimmedName)) {
                                storeCode = code;
                                console.log(`✅ 通過部分匹配找到分店簡稱: "${trimmedName}" -> "${code}"`);
                                break;
                            }
                        }
                    } else {
                        console.log(`✅ 通過精確匹配找到分店簡稱: "${trimmedName}" -> "${storeCode}"`);
                    }
                }
                
                // 如果還是找不到，嘗試通過ID匹配（兼容舊邏輯）
                if (storeCode === 'X' && storeId) {
                    // 注意：這裡的ID映射可能不準確，應該優先使用分店名稱
                    console.log(`⚠️ 無法通過分店名稱匹配，嘗試使用ID: ${storeId}`);
                }
                
                const yearMonth = `${year}${String(today.getMonth() + 1).padStart(2, '0')}`;
                // 使用预约ID作为参考（临时方案，实际应该从打印记录获取）
                const refNumber = appointment.id ? String(appointment.id).padStart(5, '0') : '00001';
                // 只显示编号部分，格式：Ref. TW-202511-00196
                const refNumberDisplay = `Ref. ${storeCode}-${yearMonth}-${refNumber}`;
                
                console.log('參考號碼生成:', {
                    storeName: storeName,
                    storeId: storeId,
                    storeCode: storeCode,
                    refNumberDisplay: refNumberDisplay
                });
                
                // 備註內容（兼容多個欄位名稱）
                const noteCandidates = [
                    appointment.notes,
                    appointment.remark,
                    appointment.waiting_notes,
                    appointment.waiting_note,
                    appointment.customer_notes,
                    appointment.additional_notes,
                    appointment.notes_display
                ];
                const rawNotes = noteCandidates.find(n => n && String(n).trim().length > 0);
                const notesHtml = rawNotes ? String(rawNotes).trim().replace(/(?:\r\n|\r|\n)/g, '<br>') : '';
                
                // 初始payload（会在打印时从实际打印内容更新）
                const printLogPayload = {
                    id_number: appointment.id_number || 'N/A',
                    name_en: nameDisplay || nameEn || '',
                    name_zh: nameZh || '',
                    member_id: appointment.member_id || '',
                    advisor_name: advisorName || '',
                    gender_age: genderAgeText,
                    ref_number: refNumberDisplay,
                    service_codes: serviceCodes || serviceNameDisplay || '',
                    date: formattedToday,
                    notes: rawNotes || '',
                    store_id: appointment.store_id,
                    services: appointment.services || [],
                    appointment_status: appointment.status
                };
                const printLogPayloadString = JSON.stringify(printLogPayload).replace(/`/g, '\\`');
                
                // 從數據庫獲取保存的標籤內容（基於證件號碼和服務名稱）
                // 優先使用 appointment.id_number，如果沒有則嘗試從其他字段獲取
                let idNumber = appointment.id_number || appointment.member_id_number || '';
                if (!idNumber || idNumber.trim() === '' || idNumber === 'N/A') {
                    // 如果沒有證件號碼，嘗試從打印記錄中查找（基於會員編號）
                    idNumber = '';
                }
                
                // 獲取服務名稱：優先從 services 數組，如果沒有則使用 service_name
                let serviceName = '';
                if (appointment.services && Array.isArray(appointment.services) && appointment.services.length > 0) {
                    serviceName = appointment.services[0].service_name || appointment.services[0].name || '';
                }
                if (!serviceName || serviceName.trim() === '') {
                    serviceName = appointment.service_name || '';
                }
                
                console.log('🔍 獲取服務名稱用於查詢:', { serviceName, idNumber, services: appointment.services });
                
                // 基於服務名稱從數據庫獲取保存的標籤內容（即使沒有證件號碼也可以）
                if (serviceName && serviceName.trim() !== '' && serviceName !== 'N/A') {
                    // 如果有證件號碼，同時傳遞；如果沒有，只傳遞服務名稱
                    const queryParams = new URLSearchParams({
                        service_name: serviceName
                    });
                    if (idNumber && idNumber.trim() !== '' && idNumber !== 'N/A') {
                        queryParams.append('id_number', idNumber);
                    }
                    
                    fetch(`/api/print_records/label_content?${queryParams.toString()}`)
                        .then(response => {
                            if (!response.ok) {
                                console.warn(`⚠️ 獲取保存的標籤內容失敗 (HTTP ${response.status})，將使用初始值`);
                                // 不拋出錯誤，直接使用初始值
                                return { success: false, data: null };
                            }
                            return response.json();
                        })
                        .then(result => {
                            let savedLabelData = null;
                            if (result.success && result.data) {
                                savedLabelData = result.data;
                                console.log('✅ 從數據庫獲取保存的標籤內容:', savedLabelData);
                            }
                            
                            // 使用保存的標籤內容覆蓋初始值
                            const finalPayload = {
                                id_number: savedLabelData?.id_number || printLogPayload.id_number,
                                name_en: savedLabelData?.name_en || printLogPayload.name_en,
                                name_zh: savedLabelData?.name_zh || printLogPayload.name_zh,
                                advisor_name: savedLabelData?.advisor_name || printLogPayload.advisor_name,
                                gender_age: savedLabelData?.gender_age || printLogPayload.gender_age,
                                ref_number: savedLabelData?.ref_number || printLogPayload.ref_number,
                                service_codes: savedLabelData?.service_codes || printLogPayload.service_codes,
                                date: savedLabelData?.date || printLogPayload.date,
                                notes: savedLabelData?.notes || printLogPayload.notes
                            };
                            
                            // 創建打印窗口
                            createPrintWindow(finalPayload, printLogPayload, appointmentId, appointment);
                        })
                        .catch(error => {
                            console.error('❌ 獲取保存的標籤內容失敗:', error);
                            // 如果獲取失敗，使用初始值
                            createPrintWindow(printLogPayload, printLogPayload, appointmentId, appointment);
                        });
                } else {
                    // 如果沒有服務名稱，直接使用初始值創建打印窗口
                    console.log('⚠️ 沒有服務名稱，跳過從數據庫獲取保存的標籤內容');
                    createPrintWindow(printLogPayload, printLogPayload, appointmentId, appointment);
                }
            } else {
                console.error('API返回錯誤:', data);
                alert(`無法獲取預約信息: ${data.error || data.message || '未知錯誤'}`);
            }
        })
        .catch(error => {
            console.error('獲取預約信息失敗:', error);
            alert(`獲取預約信息失敗: ${error.message}`);
        });
}

// 創建打印窗口的函數
function createPrintWindow(finalPayload, printLogPayload, appointmentId, appointment) {
    const printWindow = window.open('', '_blank', 'width=800,height=600');
    const printLogPayloadString = JSON.stringify(printLogPayload).replace(/`/g, '\\`').replace(/\$/g, '\\$');
    
    // 生成打印內容
    const printContent = `
                    <!DOCTYPE html>
                    <html>
                    <head>
                        <meta charset="UTF-8">
                        <title>標籤打印</title>
                        <style>
                            @media print {
                                @page { 
                                    size: 65mm 25mm;
                                    margin: 0;
                                }
                                body { 
                                    margin: 0; 
                                    padding: 0; 
                                    font-size: 4px;
                                    width: 65mm;
                                    height: 25mm;
                                    display: block !important;
                                    overflow: hidden;
                                }
                                .toolbar { display: none !important; }
                                .page { width: 65mm !important; height: 25mm !important; margin: 0 !important; padding: 0 !important; }
                                .label-container {
                                    font-size: 12px !important;
                                    line-height: 0.75 !important;
                                    padding: 0.4mm 0.6mm !important;
                                    display: flex;
                                    flex-direction: column;
                                    justify-content: flex-start;
                                    align-items: flex-start;
                                }
                                .editable-field {
                                    margin: 0.1mm 0 !important;
                                    padding: 0 !important;
                                    min-height: 0 !important;
                                    border: none !important;
                                    text-align: left !important;
                                }
                                .editable-field:first-of-type { margin-top: 0 !important; }
                                .editable-field:last-of-type { margin-bottom: 0 !important; }
                            }
                            html, body {
                                margin: 0;
                                padding: 0;
                                font-family: Arial, sans-serif;
                                background: #ffffff;
                                font-size: 11px;
                            }
                            body {
                                display: flex;
                                flex-direction: column;
                                align-items: center;
                                gap: 12px;
                                padding: 12px;
                                box-sizing: border-box;
                            }
                            .toolbar {
                                display: flex;
                                align-items: center;
                                gap: 8px;
                                margin-bottom: 8px;
                                padding: 6px 8px;
                                background: #f5f7ff;
                                border: 1px solid #e0e5ff;
                                border-radius: 4px;
                                color: #334;
                                font-size: 11px;
                            }
                            .toolbar button {
                                padding: 4px 10px;
                                border: 1px solid #3355ff;
                                background: #3355ff;
                                color: #fff;
                                border-radius: 3px;
                                cursor: pointer;
                                font-size: 11px;
                            }
                            .toolbar button.secondary {
                                background: #fff;
                                color: #3355ff;
                            }
                            .page {
                                width: 65mm;
                                height: 25mm;
                                padding: 1.2mm;
                                background: #fff;
                                border: none;
                                border-radius: 0;
                                box-shadow: none;
                                box-sizing: border-box;
                                page-break-after: avoid;
                                page-break-inside: avoid;
                                display: flex;
                                justify-content: flex-start;
                                align-items: flex-start;
                            }
                            .label-container {
                                width: 100%;
                                height: 100%;
                                padding: 3mm;
                                background: #ffffff;
                                box-sizing: border-box;
                                font-size: 20px;
                                line-height: 1.2;
                            }
                            .editable-field {
                                margin: 1mm 0 !important;
                                word-wrap: break-word;
                                overflow-wrap: break-word;
                                white-space: pre-wrap;
                                border: 1px dashed transparent;
                                padding: 0 !important;
                                min-height: 14px;
                            }
                            .editable-field:focus {
                                outline: none;
                                border-color: #007bff;
                                background: #eef5ff;
                            }
                            .instruction {
                                font-size: 10px;
                                color: #666;
                            }
                        </style>
                    </head>
                    <body>
                        <div class="toolbar">
                            <span class="instruction">點擊內容可修改，確認後按「打印」。</span>
                            <button id="printBtn">打印</button>
                            <button id="closeBtn" class="secondary">關閉</button>
                        </div>
                        <div class="page">
                            <div class="label-container">
                                <!-- 1. 香港身份證號碼 -->
                                <div class="editable-field" contenteditable="true" data-field="id_number">${finalPayload.id_number || 'N/A'}</div>
                                
                                <!-- 2. 姓名（中文名和英文名） -->
                                <div class="editable-field" contenteditable="true" data-field="name_en" style="font-family: Arial, sans-serif;">${finalPayload.name_en || ''}</div>
                                
                                <!-- 3. 顧問名字（只显示名字） -->
                                ${finalPayload.advisor_name ? `<div class="editable-field" contenteditable="true" data-field="advisor_name" style="font-family: Arial, sans-serif;">${finalPayload.advisor_name}</div>` : ''}
                                
                                <!-- 4. 性別/歲數 -->
                                <div class="editable-field" contenteditable="true" data-field="gender_age">${finalPayload.gender_age || ''}</div>
                                
                                <!-- 5. 參考號碼 -->
                                <div class="editable-field" contenteditable="true" data-field="ref_number">${finalPayload.ref_number || ''}</div>
                                
                                <!-- 6. 服務碼（如果找不到服務碼，顯示服務名稱） -->
                                <div class="editable-field" contenteditable="true" data-field="service_codes">${finalPayload.service_codes || ''}</div>
                                
                                <!-- 7. 日期 -->
                                <div class="editable-field" contenteditable="true" data-field="date">${finalPayload.date || ''}</div>
                                
                                <!-- 8. 備註 -->
                                <div class="editable-field" contenteditable="true" data-field="notes">${finalPayload.notes ? finalPayload.notes.replace(/(?:\r\n|\r|\n)/g, '<br>') : ''}</div>
                            </div>
                        </div>
                        
                        <script>
                            (function() {
                                console.log('🔧 打印窗口腳本初始化...');
                                const printBtn = document.getElementById('printBtn');
                                const closeBtn = document.getElementById('closeBtn');
                                const logPayload = ${printLogPayloadString};
                                const appointmentId = ${appointmentId};
                                console.log('📦 logPayload 已設置:', logPayload);
                                console.log('📦 logPayload.services:', logPayload.services);
                                console.log('📦 appointmentId:', appointmentId);
                                if (printBtn) {
                                    console.log('✅ 找到打印按鈕');
                                    printBtn.addEventListener('click', function() {
                                        console.log('🖨️ 打印按鈕被點擊，開始收集標籤內容...');
                                        // 从打印窗口读取实际打印的内容
                                        const actualPayload = {
                                            id_number: document.querySelector('[data-field="id_number"]')?.textContent?.trim() || '',
                                            name_en: document.querySelector('[data-field="name_en"]')?.textContent?.trim() || '',
                                            member_id: document.querySelector('[data-field="member_id"]')?.textContent?.trim() || logPayload.member_id || '',
                                            advisor_name: document.querySelector('[data-field="advisor_name"]')?.textContent?.trim() || '',
                                            gender_age: document.querySelector('[data-field="gender_age"]')?.textContent?.trim() || '',
                                            ref_number: document.querySelector('[data-field="ref_number"]')?.textContent?.trim() || '',
                                            service_codes: document.querySelector('[data-field="service_codes"]')?.textContent?.trim() || '',
                                            date: document.querySelector('[data-field="date"]')?.textContent?.trim() || '',
                                            notes: document.querySelector('[data-field="notes"]')?.textContent?.trim() || '',
                                            store_id: logPayload.store_id,
                                            services: logPayload.services || [],
                                            appointment_status: logPayload.appointment_status
                                        };
                                        console.log('📋 收集到的實際打印內容:', actualPayload);
                                        console.log('📦 logPayload:', logPayload);
                                        
                                        // 保存修改後的標籤內容到數據庫
                                        const labelData = {
                                            id_number: actualPayload.id_number || logPayload.id_number || '',
                                            name_en: actualPayload.name_en || logPayload.name_en || '',
                                            name_zh: actualPayload.name_zh || logPayload.name_zh || '',
                                            advisor_name: actualPayload.advisor_name || logPayload.advisor_name || '',
                                            gender_age: actualPayload.gender_age || logPayload.gender_age || '',
                                            ref_number: actualPayload.ref_number || logPayload.ref_number || '',
                                            service_codes: actualPayload.service_codes || logPayload.service_codes || '',
                                            date: actualPayload.date || logPayload.date || '',
                                            notes: actualPayload.notes || logPayload.notes || ''
                                        };
                                        console.log('💾 準備保存的標籤數據:', labelData);
                                        
                                        // 獲取證件號碼和服務名稱（優先從實際打印內容獲取，然後從logPayload獲取）
                                        const idNumber = actualPayload.id_number || logPayload.id_number || '';
                                        console.log('🆔 證件號碼:', idNumber);
                                        
                                        // 獲取服務名稱：優先從 services 數組，如果沒有則使用 service_codes 或 appointment 中的服務名稱
                                        let serviceName = '';
                                        console.log('🔍 開始獲取服務名稱...');
                                        console.log('  - logPayload.services:', logPayload.services);
                                        console.log('  - logPayload.services 類型:', typeof logPayload.services);
                                        console.log('  - logPayload.services 是數組?', Array.isArray(logPayload.services));
                                        console.log('  - logPayload.services.length:', logPayload.services ? logPayload.services.length : 'N/A');
                                        
                                        if (logPayload.services && Array.isArray(logPayload.services) && logPayload.services.length > 0) {
                                            // 從 services 數組中獲取服務名稱
                                            serviceName = logPayload.services[0].service_name || logPayload.services[0].name || '';
                                            console.log('  - 從 services[0] 獲取:', serviceName);
                                        }
                                        
                                        // 如果還沒有服務名稱，從 service_codes 或其他字段獲取
                                        if (!serviceName || serviceName.trim() === '') {
                                            serviceName = logPayload.service_codes || logPayload.service_name || '';
                                            console.log('  - 從 service_codes/service_name 獲取:', serviceName);
                                        }
                                        
                                        console.log('✅ 最終獲取的服務名稱:', serviceName);
                                        console.log('  - 服務名稱有效?', serviceName && serviceName.trim() !== '' && serviceName !== 'N/A');
                                        
                                        // 保存到數據庫（通過API）- 基於服務名稱保存，即使沒有證件號碼也可以保存
                                        if (serviceName && serviceName.trim() !== '' && serviceName !== 'N/A') {
                                            console.log('💾 開始保存標籤內容到數據庫:', { idNumber, serviceName, labelData });
                                            fetch('/api/print_records/label_content', {
                                                method: 'POST',
                                                headers: {
                                                    'Content-Type': 'application/json'
                                                },
                                                body: JSON.stringify({
                                                    id_number: idNumber || '',
                                                    service_name: serviceName,
                                                    modified_label_content: labelData
                                                })
                                            })
                                            .then(response => {
                                                console.log('📡 API 響應狀態:', response.status, response.statusText);
                                                if (!response.ok) {
                                                    throw new Error('HTTP error! status: ' + response.status);
                                                }
                                                return response.json();
                                            })
                                            .then(result => {
                                                console.log('📥 API 返回結果:', result);
                                                if (result.success) {
                                                    console.log('✅ 標籤內容已保存到數據庫:', result.message || '保存成功', labelData);
                                                } else {
                                                    console.error('❌ 保存標籤內容失敗:', result.error);
                                                }
                                            })
                                            .catch(error => {
                                                console.error('❌ 保存標籤內容時發生錯誤:', error);
                                            });
                                        } else {
                                            console.warn('⚠️ 服務名稱無效，跳過保存:', { serviceName, logPayload });
                                        }
                                        
                                        try {
                                            if (window.opener && typeof window.opener.__logWaitingAreaPrint === 'function') {
                                                window.opener.__logWaitingAreaPrint(appointmentId, actualPayload);
                                            }
                                        } catch (err) {
                                            console.error('通知父窗口保存打印記錄失敗:', err);
                                        }
                                        window.focus();
                                        window.print();
                                    });
                                }
                                if (closeBtn) {
                                    closeBtn.addEventListener('click', function() {
                                        window.close();
                                    });
                                }
                            })();
                        </script>
                    </body>
                    </html>
                `;
                
    printWindow.document.write(printContent);
    printWindow.document.close();
}

// 打開編輯備註 Modal
function openEditNotesModal(appointmentId) {
    console.log('打開編輯備註 Modal:', appointmentId);
    const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
    if (!appointment) {
        showMessage('找不到預約數據', 'error');
        return;
    }
    
    // 設置Modal數據
    document.getElementById('editNotesAppointmentId').value = appointmentId;
    document.getElementById('editNotesTextarea').value = appointment.notes || '';
    
    // 顯示Modal
    const modal = new bootstrap.Modal(document.getElementById('editNotesModal'));
    modal.show();
}

// 保存編輯備註
function saveEditNotes() {
    const appointmentId = document.getElementById('editNotesAppointmentId').value;
    const notes = document.getElementById('editNotesTextarea').value.trim();
    
    console.log('保存編輯備註:', appointmentId, notes);
    
    fetch(`/api/appointments/${appointmentId}`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            notes: notes
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            console.log('備註更新成功');
            
            // 關閉Modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('editNotesModal'));
            if (modal) {
                modal.hide();
            }
            
            showMessage('備註更新成功', 'success');
            
            // 重新載入等候區資料
            loadWaitingAppointments();
        } else {
            console.error('備註更新失敗:', data.error);
            showMessage('備註更新失敗: ' + (data.error || '未知錯誤'), 'error');
        }
    })
    .catch(error => {
        console.error('更新備註失敗:', error);
        showMessage('更新備註失敗', 'error');
    });
}

// 更新等候區備註
function updateWaitingNotes(appointmentId, notes) {
    console.log('更新等候區備註:', appointmentId, notes);
    
    fetch(`/api/appointments/${appointmentId}`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            notes: notes
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            console.log('備註更新成功');
            showMessage('備註更新成功', 'success');
        } else {
            console.error('備註更新失敗:', data.error);
            showMessage('備註更新失敗', 'error');
        }
    })
    .catch(error => {
        console.error('更新備註失敗:', error);
        showMessage('更新備註失敗', 'error');
    });
}

// 分離中英文名字
function splitCustomerName(customerName, customerNameEn) {
    let chineseName = '';
    let englishName = '';
    
    // 如果有单独的英文名字字段，直接使用
    if (customerNameEn) {
        englishName = customerNameEn;
    }
    
    // 处理customer_name字段
    if (customerName) {
        const name = customerName.trim();
        
        // 找到第一個中文字符的位置
        let chineseStart = -1;
        for (let i = 0; i < name.length; i++) {
            const char = name[i];
            if (char >= '\u4e00' && char <= '\u9fff') {
                chineseStart = i;
                break;
            }
        }
        
        if (chineseStart > 0) {
            // 有英文和中文部分
            const englishPart = name.substring(0, chineseStart).trim();
            const chinesePart = name.substring(chineseStart).trim();
            
            // 進一步處理：如果中文部分後面還有英文
            let chineseEnd = -1;
            for (let i = 0; i < chinesePart.length; i++) {
                const char = chinesePart[i];
                if (char >= '\u4e00' && char <= '\u9fff') {
                    chineseEnd = i;
                } else {
                    break;
                }
            }
            
            if (chineseEnd >= 0) {
                const pureZh = chinesePart.substring(0, chineseEnd + 1).trim();
                const extraEn = chinesePart.substring(chineseEnd + 1).trim();
                
                if (pureZh) {
                    chineseName = pureZh;
                }
                if (!englishName && englishPart) {
                    englishName = englishPart;
                }
                if (!englishName && extraEn) {
                    englishName = extraEn;
                } else if (extraEn) {
                    englishName = (englishName ? englishName + ' ' : '') + extraEn;
                }
            } else {
                if (chinesePart) {
                    chineseName = chinesePart;
                }
                if (!englishName && englishPart) {
                    englishName = englishPart;
                }
            }
        } else if (chineseStart === 0) {
            // 只有中文部分
            chineseName = name;
        } else {
            // 只有英文部分
            if (!englishName) {
                englishName = name;
            }
        }
    }
    
    return { chineseName, englishName };
}

// 顯示等候區預約
function displayWaitingAppointments(appointments) {
    const tbody = document.getElementById('waitingAreaTableBody');
    
    if (appointments.length === 0) {
        tbody.innerHTML = '<tr><td colspan="14" class="text-center text-muted">暫無等候中的預約</td></tr>';
        return;
    }
    
    tbody.innerHTML = '';
    
    appointments.forEach(appointment => {
        console.log('调试：渲染预约记录:', appointment.id, appointment.customer_name);
        console.log('调试：英文名字字段:', {
            customer_name_en: appointment.customer_name_en,
            name_en: appointment.name_en,
            member_name_en: appointment.member_name_en,
            name_en_final: appointment.name_en_final
        });
        
        // 分離中英文名字用於顯示
        // customer_name 字段存儲的是中文名字（即使看起來像英文，如"ZJH"）
        // name_en 或 customer_name_en 字段存儲的是英文名字
        const chineseName = appointment.customer_name || '';
        const englishName = appointment.customer_name_en || appointment.name_en || appointment.member_name_en || appointment.name_en_final || '';
        
        const row = document.createElement('tr');
        row.setAttribute('data-appointment-id', appointment.id);
        row.innerHTML = `
            <td>${appointment.appointment_time || ''}</td>
            <td>${appointment.id_number || ''}</td>
            <td>${chineseName}</td>
            <td>${englishName}</td>
            <td>
                ${appointment.member_id || ''}
                ${!appointment.member_id ? `<button class="btn btn-sm btn-success ms-1" onclick="openQuickAddMemberModal(${appointment.id})" style="font-size: 0.7rem; padding: 0.2rem 0.4rem;" title="新增會員">
                    <i class="bi bi-person-plus"></i> 新增會員
                </button>` : ''}
            </td>
            <td>${appointment.gender || ''}</td>
            <td>${appointment.customer_phone || ''}</td>
            <td>${appointment.service_names_display || appointment.service_name || ''}</td>
            <td>${appointment.room_name || getRoomName(appointment.room_id) || ''}</td>
            <td>${appointment.staff_names_display || appointment.staff_name || getStaffName(appointment.staff_id) || ''}</td>
            <td>${appointment.referrer_name || ''}</td>
            <td>
                <div class="d-flex align-items-center justify-content-between">
                    <span class="text-truncate" style="max-width: 100px;" title="${appointment.notes || ''}">${appointment.notes || '無'}</span>
                    <button class="btn btn-outline-info btn-sm" onclick="openEditNotesModal(${appointment.id})" title="編輯備註" style="padding: 2px 5px; font-size: 0.7rem; border: none; background: none;">
                        <i class="bi bi-pencil-square text-info" style="font-size: 0.9em;"></i>
                    </button>
                </div>
            </td>
            <td>
                <div class="d-flex align-items-center">
                    <span class="badge ${getStatusBadgeClass(appointment.status)}" style="font-size: 0.8rem;">${appointment.status || '到達'}</span>
                    <button class="btn btn-outline-success btn-sm ms-2" onclick="openWaitingStatusUpdateModal(${appointment.id})" title="更新狀態" style="padding: 3px 6px; font-size: 0.8rem; border: none; background: none;">
                        <i class="bi bi-pencil-square text-success" style="font-size: 1em;"></i>
                    </button>
                </div>
            </td>
            <td>
                <div class="d-flex gap-1">
                    <button class="btn btn-sm btn-outline-secondary btn-edit-waiting_area" onclick="editWaitingAppointment(${appointment.id})" style="font-size: 0.75rem; padding: 0.25rem 0.5rem;">
                    <i class="bi bi-pencil"></i> 編輯
                </button>
                    <button class="btn btn-sm btn-primary btn-edit-waiting_area" onclick="processToBilling(${appointment.id})" style="font-size: 0.75rem; padding: 0.25rem 0.5rem;">
                    <i class="bi bi-receipt"></i> 開單
                </button>
                    <button class="btn btn-sm btn-info debug-print-btn" onclick="printLabelFromWaiting(${appointment.id})" style="font-size: 0.75rem; padding: 0.25rem 0.5rem; display: inline-block !important;" title="打印標籤">
                    <i class="bi bi-printer"></i> 打印
                </button>
                    <button class="btn btn-sm btn-success" onclick="openBodyCheck2(${appointment.id})" style="font-size: 0.75rem; padding: 0.25rem 0.5rem;" title="打開體檢頁面">
                    <i class="bi bi-file-earmark-medical"></i> 體檢
                </button>
                </div>
            </td>

        `;
        tbody.appendChild(row);
    });
}

// 篩選等候區預約
function filterWaitingAppointments() {
    const storeFilter = document.getElementById('filterStoreSelect').value;
    const customerNameFilter = document.getElementById('filterCustomerName').value.toLowerCase();
    const phoneFilter = document.getElementById('filterPhone').value.toLowerCase();
    
    filteredWaitingAppointments = allWaitingAppointments.filter(appointment => {
        const matchesStore = !storeFilter || appointment.store_id == storeFilter;
        const matchesCustomerName = !customerNameFilter || 
            (appointment.customer_name && appointment.customer_name.toLowerCase().includes(customerNameFilter));
        const matchesPhone = !phoneFilter || 
            (appointment.customer_phone && appointment.customer_phone.includes(phoneFilter));
        
        return matchesStore && matchesCustomerName && matchesPhone;
    });
    
    console.log('篩選後的等候區預約:', filteredWaitingAppointments.length);
    displayWaitingAppointments(filteredWaitingAppointments);
}

// 重置篩選器
function resetFilters() {
    document.getElementById('filterStoreSelect').value = '';
    document.getElementById('filterCustomerName').value = '';
    document.getElementById('filterPhone').value = '';
    displayWaitingAppointments(allWaitingAppointments);
}

// 載入分店數據
function loadStores() {
    fetch('/api/stores')
        .then(response => response.json())
        .then(data => {
            if (data.success && data.data) {
                const storeSelect = document.getElementById('filterStoreSelect');
                if (!storeSelect) {
                    console.error('找不到分店下拉框元素 filterStoreSelect');
                    return;
                }
                
                storeSelect.innerHTML = '<option value="">全部</option>';
                
                data.data.forEach(store => {
                    const option = document.createElement('option');
                    option.value = store.id;
                    option.textContent = store.store_name || store.name || `分店 ${store.id}`;
                    storeSelect.appendChild(option);
                });
                
                console.log('分店選項已載入，共', data.data.length, '個分店');
            } else {
                console.error('載入分店數據失敗:', data.error || '未知錯誤');
            }
        })
        .catch(error => {
            console.error('載入分店數據失敗:', error);
        });
}

// 獲取房間名稱
function getRoomName(roomId) {
    if (!roomId) return '';
    // 使用後端返回的room_name，如果沒有則返回ID
    return `房間 ${roomId}`;
}

// 獲取員工名稱
function getStaffName(staffId) {
    if (!staffId) return '';
    // 使用後端返回的staff_name，如果沒有則返回ID
    return `員工 ${staffId}`;
}

// 開單處理 - 直接打開編輯頁面填充預約信息
function processToBilling(appointmentId) {
    console.log('⚡ 開單處理預約ID:', appointmentId);
    
    const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
    if (!appointment) {
        showMessage('找不到預約數據', 'error');
        return;
    }
    
    // 獲取預約的詳細信息（包括服務項目）
    fetch(`/api/appointments/${appointmentId}`)
        .then(response => {
            if (!response.ok) {
                return response.json().then(errorData => {
                    throw new Error(errorData.error || `HTTP ${response.status}: ${response.statusText}`);
                });
            }
            return response.json();
        })
        .then(data => {
            console.log('📋 API返回數據:', data);
            
            // 處理API響應格式：API返回 {success: true, data: {...}}
            let appointmentData = null;
            if (data.success && data.data) {
                appointmentData = data.data;
            } else if (data.success && data.appointment) {
                // 兼容舊格式
                appointmentData = data.appointment;
            } else if (data.success) {
                // 如果沒有 data 或 appointment 字段，可能是直接返回數據
                appointmentData = data;
                // 排除元數據字段
                const {success, error, message, ...rest} = appointmentData;
                appointmentData = rest;
            } else {
                throw new Error(data.error || '獲取預約詳細信息失敗');
            }
            
            if (!appointmentData || Object.keys(appointmentData).length === 0) {
                throw new Error('預約數據為空');
            }
            
            console.log('✅ 獲取預約詳細信息:', appointmentData);
            
            // 將預約信息保存到 sessionStorage，供開單頁面使用
            const appointmentInfo = {
                appointment_id: appointmentId,
                member_id: appointmentData.member_id || appointment.member_id || '',
                // 中文名：优先使用 customer_name，如果没有则尝试其他字段
                customer_name: appointmentData.customer_name || appointment.customer_name || appointmentData.name_zh || '',
                // 英文名：优先使用 customer_name_en，其次 name_en，最后尝试 member_name_en
                customer_name_en: appointmentData.customer_name_en || appointment.customer_name_en || appointmentData.name_en || appointmentData.member_name_en || '',
                // 同时保存其他可能的字段名，供前端使用
                name_zh: appointmentData.name_zh || appointmentData.customer_name || '',
                name_en: appointmentData.name_en || appointmentData.customer_name_en || appointmentData.member_name_en || '',
                member_name: appointmentData.member_name || '',
                member_name_en: appointmentData.member_name_en || '',
                customer_phone: appointmentData.customer_phone || appointment.customer_phone || appointmentData.phone || '',
                id_number: appointmentData.id_number || appointment.id_number || '',
                store_id: appointmentData.store_id || appointment.store_id || '',
                services: appointmentData.services || [], // 服務項目列表
                referrer: appointmentData.referrer_name || appointmentData.referrer || appointment.referrer_name || appointment.referrer || '', // 推薦人（優先使用referrer_name）
                notes: appointmentData.notes || appointment.notes || '',
                // 预付定金信息
                deposit_amount: appointmentData.deposit_amount || appointment.deposit_amount || 0,
                deposit_date: appointmentData.deposit_date || appointment.deposit_date || '',
                collection_amount: appointmentData.collection_amount || appointment.collection_amount || 0,
                balance: appointmentData.balance || appointment.balance || 0
            };
            
            sessionStorage.setItem('open_billing_from_appointment', JSON.stringify(appointmentInfo));
            console.log('💾 已保存預約信息到 sessionStorage:', appointmentInfo);
            
            // 跳轉到開單管理頁面（會自動打開編輯模態框並填充數據）
            window.location.href = '/billing';
        })
        .catch(error => {
            console.error('❌ 獲取預約詳細信息錯誤:', error);
            console.error('錯誤詳情:', error.message, error.stack);
            showMessage(`獲取預約詳細信息失敗: ${error.message}`, 'error');
        });
}

// 批量開單處理
function openProcessToBillingModal() {
    const selectedRows = document.querySelectorAll('#waitingAreaTableBody tr input[type="checkbox"]:checked');
    if (selectedRows.length === 0) {
        showMessage('請選擇要開單處理的預約', 'warning');
        return;
    }
    
    // 批量開單處理
    if (confirm(`確定要為選中的 ${selectedRows.length} 個預約創建發票嗎？`)) {
        const appointmentIds = [];
        selectedRows.forEach(checkbox => {
            const row = checkbox.closest('tr');
            const appointmentId = row.getAttribute('data-appointment-id');
            if (appointmentId) {
                appointmentIds.push(appointmentId);
            }
        });
        
        // 顯示加載彈窗
        const processingModal = new bootstrap.Modal(document.getElementById('billingProcessingModal'));
        processingModal.show();
        
        // 批量創建發票
        Promise.all(appointmentIds.map(id => 
            fetch('/api/billing/auto_create', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    appointment_id: id,
                    billing_date: new Date().toISOString().split('T')[0]
                })
            }).then(response => response.json())
        )).then(results => {
            // 隱藏加載彈窗
            processingModal.hide();
            const successCount = results.filter(r => r.success).length;
            const failCount = results.length - successCount;
            
            if (successCount > 0) {
                showMessage(`批量開單完成！成功: ${successCount} 個，失敗: ${failCount} 個`, 'success');
                
                // 立即從等候區移除成功的記錄
                const successIds = appointmentIds.filter((id, index) => results[index] && results[index].success);
                allWaitingAppointments = allWaitingAppointments.filter(a => !successIds.includes(parseInt(a.id)));
                displayWaitingAppointments(allWaitingAppointments);
                
                if (confirm('是否要查看開單管理頁面？')) {
                    window.location.href = '/billing';
                }
            } else {
                showMessage('批量開單失敗', 'error');
            }
        }).catch(error => {
            // 隱藏加載彈窗
            processingModal.hide();
            console.error('批量開單錯誤:', error);
            showMessage('批量開單錯誤', 'error');
        });
    }
}



// 匯出等候區數據
function exportWaitingArea() {
    console.log('匯出等候區數據');
    
    const appointments = filteredWaitingAppointments.length > 0 ? filteredWaitingAppointments : allWaitingAppointments;
    
    fetch('/api/appointments/export', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            appointments: appointments,
            type: 'waiting_area'
        })
    })
    .then(response => response.blob())
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `等候區_${new Date().toISOString().split('T')[0]}.xlsx`;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
    })
    .catch(error => {
        console.error('匯出錯誤:', error);
        showMessage('匯出失敗', 'error');
    });
}

// 編輯等候區預約
function editWaitingAppointment(appointmentId) {
    console.log('編輯等候區預約:', appointmentId);
    
    const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
    if (!appointment) {
        showMessage('找不到預約數據', 'error');
        return;
    }
    
    console.log('預約數據:', appointment);
    
    // 填充編輯表單 - 與預約記錄頁面保持一致
    document.getElementById('editWaitingAppointmentId').value = appointment.id;
    document.getElementById('editWaitingCustomerName').value = appointment.customer_name || '';
    const editCustomerNameEn = document.getElementById('editWaitingCustomerNameEn');
    if (editCustomerNameEn) {
        editCustomerNameEn.value = appointment.customer_name_en || '';
    }
    document.getElementById('editWaitingCustomerPhone').value = appointment.customer_phone || '';
    document.getElementById('editWaitingMemberId').value = appointment.member_id || '';
    document.getElementById('editWaitingAppointmentDate').value = appointment.appointment_date || '';
    document.getElementById('editWaitingAppointmentTime').value = appointment.appointment_time || '';
    
    // 處理服務數據
    loadServicesForWaitingEdit().then(() => {
        if (appointment.services && appointment.services.length > 0) {
            console.log('使用預約數據中的服務項目:', appointment.services);
            displayAppointmentServices(appointment.services);
        } else {
            console.log('預約數據中沒有服務，從API載入');
            loadAppointmentServices(appointmentId);
        }
    });
    
    // 設置備註
    const editNotesElement = document.getElementById('editWaitingNotes');
    if (editNotesElement) {
        editNotesElement.value = appointment.notes || '';
    }
    document.getElementById('editWaitingIdType').value = appointment.id_type || '';
    document.getElementById('editWaitingIdNumber').value = appointment.id_number || '';
    document.getElementById('editWaitingAppointmentCategory').value = appointment.appointment_category || '報告';
    document.getElementById('editWaitingDepositDate').value = appointment.deposit_date || '';
    document.getElementById('editWaitingDepositAmount').value = appointment.deposit_amount || '';
    document.getElementById('editWaitingCollectionAmount').value = appointment.collection_amount || '';
    document.getElementById('editWaitingBalance').value = appointment.balance || '';
    document.getElementById('editWaitingRegisterDate').value = appointment.register_date || '';
    
    // 性別選項
    if (document.getElementById('editWaitingGenderSelect')) {
        document.getElementById('editWaitingGenderSelect').value = appointment.gender || '';
    }
    
    // 出生日期
    if (document.getElementById('editWaitingBirthday')) {
        document.getElementById('editWaitingBirthday').value = appointment.birthday || appointment.member_birthday || '';
    }
    
    // 載入分店選項
    fetch('/api/stores')
        .then(res => res.json())
        .then(res => {
            const sel = document.getElementById('editWaitingStoreSelect');
            if (sel) {
                sel.innerHTML = '<option value="">請選擇分店</option>';
                if (res.success && res.data && res.data.length) {
                    res.data.forEach(store => {
                        sel.innerHTML += `<option value="${store.id}">${store.store_name}</option>`;
                    });
                }
                sel.value = appointment.store_id || '';
            }
        });
    
    // 載入房間和員工數據
    loadRoomsForWaitingEdit();
    loadStaffForWaitingEdit();
    
    // 顯示 Modal
    const modal = new bootstrap.Modal(document.getElementById('editWaitingAppointmentModal'));
    modal.show();
    
    // 設置房間和員工的值（延遲設置，確保選項已載入）
    setTimeout(() => {
        if (appointment.room_id) {
            const roomSelect = document.getElementById('editWaitingRoomSelect');
            if (roomSelect) {
                roomSelect.value = appointment.room_id;
            }
        }
        if (appointment.staff_id) {
            const staffSelect = document.getElementById('editWaitingStaffSelect');
            if (staffSelect) {
                staffSelect.value = appointment.staff_id;
            }
        }
    }, 500);
}

// 載入會員信息用於等候區編輯
function loadMemberInfoForWaitingEdit(appointment) {
    console.log('載入會員信息用於等候區編輯:', appointment);
    
    // 先從預約數據中獲取基本信息
    const memberId = appointment.member_id;
    const memberIdNumber = appointment.member_id_number || appointment.id_number || '';
    const memberNameEn = appointment.member_name_en || '';
    const memberBirthday = appointment.member_birthday || '';
    
    // 設置會員ID
    if (memberId) {
        document.getElementById('editMemberId').value = memberId;
    }
    
    // 設置基本信息（從預約數據中獲取）
    if (memberIdNumber) {
        document.getElementById('editMemberIdNumber').value = memberIdNumber;
    }
    if (memberNameEn) {
        document.getElementById('editMemberNameEn').value = memberNameEn;
    }
    if (memberBirthday) {
        document.getElementById('editMemberBirthday').value = memberBirthday;
    }
    
    // 如果有會員ID，從API獲取完整的會員信息
    if (memberId) {
        fetch(`/api/member/${memberId}`)
            .then(response => response.json())
            .then(data => {
                if (data.success && data.member) {
                    const member = data.member;
                    console.log('會員詳細信息:', member);
                    
                    // 更新會員信息
                    if (member.id_number) {
                        document.getElementById('editMemberIdNumber').value = member.id_number;
                    }
                    if (member.name_en) {
                        document.getElementById('editMemberNameEn').value = member.name_en;
                    }
                    if (member.birthday) {
                        document.getElementById('editMemberBirthday').value = member.birthday;
                    }
                    
                    // 處理中文名字：從member_name中分離
                    if (member.member_name) {
                        const memberName = member.member_name;
                        // 簡單分離：找到第一個中文字符的位置
                        let chineseStart = -1;
                        for (let i = 0; i < memberName.length; i++) {
                            const char = memberName[i];
                            if (char >= '\u4e00' && char <= '\u9fff') {
                                chineseStart = i;
                                break;
                            }
                        }
                        
                        if (chineseStart > 0) {
                            // 有英文和中文部分
                            const englishPart = memberName.substring(0, chineseStart).trim();
                            const chinesePart = memberName.substring(chineseStart).trim();
                            
                            // 進一步處理：如果中文部分後面還有英文
                            let chineseEnd = -1;
                            for (let i = 0; i < chinesePart.length; i++) {
                                const char = chinesePart[i];
                                if (char >= '\u4e00' && char <= '\u9fff') {
                                    chineseEnd = i;
                                } else {
                                    break;
                                }
                            }
                            
                            if (chineseEnd >= 0) {
                                const pureZh = chinesePart.substring(0, chineseEnd + 1).trim();
                                if (pureZh) {
                                    document.getElementById('editMemberNameZh').value = pureZh;
                                }
                                if (!memberNameEn && englishPart) {
                                    document.getElementById('editMemberNameEn').value = englishPart;
                                }
                            } else {
                                if (chinesePart) {
                                    document.getElementById('editMemberNameZh').value = chinesePart;
                                }
                                if (!memberNameEn && englishPart) {
                                    document.getElementById('editMemberNameEn').value = englishPart;
                                }
                            }
                        } else if (chineseStart === 0) {
                            // 只有中文部分
                            document.getElementById('editMemberNameZh').value = memberName;
                        } else {
                            // 只有英文部分
                            if (!memberNameEn) {
                                document.getElementById('editMemberNameEn').value = memberName;
                            }
                        }
                    }
                }
            })
            .catch(error => {
                console.error('載入會員詳細信息失敗:', error);
            });
    } else {
        // 如果沒有會員ID，嘗試從customer_name中分離中英文名字
        if (appointment.customer_name) {
            const customerName = appointment.customer_name;
            let chineseStart = -1;
            for (let i = 0; i < customerName.length; i++) {
                const char = customerName[i];
                if (char >= '\u4e00' && char <= '\u9fff') {
                    chineseStart = i;
                    break;
                }
            }
            
            if (chineseStart > 0) {
                const englishPart = customerName.substring(0, chineseStart).trim();
                const chinesePart = customerName.substring(chineseStart).trim();
                
                if (!memberNameEn && englishPart) {
                    document.getElementById('editMemberNameEn').value = englishPart;
                }
                
                let chineseEnd = -1;
                for (let i = 0; i < chinesePart.length; i++) {
                    const char = chinesePart[i];
                    if (char >= '\u4e00' && char <= '\u9fff') {
                        chineseEnd = i;
                    } else {
                        break;
                    }
                }
                
                if (chineseEnd >= 0) {
                    const pureZh = chinesePart.substring(0, chineseEnd + 1).trim();
                    if (pureZh) {
                        document.getElementById('editMemberNameZh').value = pureZh;
                    }
                } else if (chinesePart) {
                    document.getElementById('editMemberNameZh').value = chinesePart;
                }
            } else if (chineseStart === 0) {
                document.getElementById('editMemberNameZh').value = customerName;
            } else if (!memberNameEn) {
                document.getElementById('editMemberNameEn').value = customerName;
            }
        }
    }
}

// 載入房間數據用於等候區編輯
function loadRoomsForWaitingEdit() {
    console.log('載入房間數據用於等候區編輯');
    
    // 優先取得用戶分店；若為空則加載所有/允許後端按權限過濾
    fetch('/api/my_store')
        .then(response => response.json())
        .then(ms => {
            const storeId = (ms && ms.store_id) ? ms.store_id : null;
            const url = storeId ? `/api/rooms?store_id=${storeId}` : '/api/rooms';
            return fetch(url);
        })
        .catch(err => {
            console.warn('獲取用戶分店信息失敗，改為加載所有可見房間:', err);
            return fetch('/api/rooms');
        })
                    .then(response => response.json())
                    .then(data => {
                        const roomSelect = document.getElementById('editWaitingRoomSelect');
                        roomSelect.innerHTML = '<option value="">請選擇房間</option>';
            if (data && data.data) {
                data.data.forEach(room => {
                                const option = document.createElement('option');
                                option.value = room.id;
                    option.textContent = room.room_name;
                                roomSelect.appendChild(option);
                            });
                console.log('房間數據載入完成:', data.data.length);
                        }
                    })
                    .catch(error => {
                        console.error('載入房間數據失敗:', error);
        });
}

// 載入員工數據用於等候區編輯（只顯示consult職位）
function loadStaffForWaitingEdit() {
    console.log('載入員工數據用於等候區編輯（consult職位）');
    
    // 優先取得用戶分店；若為空則加載全部（由後端按權限返回）
    fetch('/api/my_store')
        .then(response => response.json())
        .then(ms => {
            const storeId = (ms && ms.store_id) ? ms.store_id : null;
            // 使用 search_by_position API 只獲取consult職位的員工
            const url = storeId 
                ? `/api/staff/search_by_position?position=consult&store_id=${storeId}` 
                : '/api/staff/search_by_position?position=consult';
            return fetch(url);
        })
        .catch(err => {
            console.warn('獲取用戶分店信息失敗，改為加載所有consult員工:', err);
            return fetch('/api/staff/search_by_position?position=consult');
        })
                    .then(response => response.json())
                    .then(data => {
                        const staffSelect = document.getElementById('editWaitingStaffSelect');
                        staffSelect.innerHTML = '<option value="">請選擇consult</option>';
            if (data && data.data) {
                            if (data.data.length === 0) {
                                // 如果没有consult员工，显示提示
                                const option = document.createElement('option');
                                option.value = '';
                                option.textContent = '暫無consult，請先添加consult職位的員工';
                                option.disabled = true;
                                option.style.color = '#dc3545';
                                staffSelect.appendChild(option);
                                console.warn('⚠️ 沒有找到consult職位的員工');
                            } else {
                                data.data.forEach(staff => {
                                    const option = document.createElement('option');
                                    option.value = staff.id;
                                    option.textContent = staff.name_zh || staff.name || staff.staff_name;
                                    staffSelect.appendChild(option);
                                });
                                console.log('consult員工數據載入完成:', data.data.length);
                            }
                        }
                    })
                    .catch(error => {
                        console.error('載入consult員工數據失敗:', error);
                    });
}

// 載入分店數據用於等候區編輯
function loadStoresForWaitingEdit() {
    console.log('載入分店數據用於等候區編輯');
    
    fetch('/api/stores')
        .then(response => response.json())
        .then(data => {
            const storeSelect = document.getElementById('editMemberStore');
            storeSelect.innerHTML = '<option value="">請選擇分店</option>';
            
            if (data.success && data.data) {
                data.data.forEach(store => {
                    const option = document.createElement('option');
                    option.value = store.id;
                    option.textContent = store.store_name;
                    storeSelect.appendChild(option);
                });
                console.log('分店數據載入完成:', data.data.length);
            }
        })
        .catch(error => {
            console.error('載入分店數據失敗:', error);
        });
}

// 全局變量：存儲所有可用的服務項目
let allServicesForWaitingEdit = [];

// 載入服務項目數據用於等候區編輯
function loadServicesForWaitingEdit() {
    console.log('載入服務項目數據用於等候區編輯');
    
    return fetch('/api/services')
        .then(response => response.json())
        .then(data => {
            if (data.success && data.data) {
                allServicesForWaitingEdit = data.data;
                console.log('服務項目數據載入完成:', data.data.length);
                return data.data;
            }
            return [];
        })
        .catch(error => {
            console.error('載入服務項目數據失敗:', error);
            return [];
        });
}

// 顯示預約的服務項目（直接使用提供的服務數據）
function displayAppointmentServices(services) {
    console.log('顯示服務項目:', services);
    
    // 清空容器
    const container = document.getElementById('editWaitingServicesContainer');
    if (!container) {
        console.error('找不到 editServicesContainer');
        return;
    }
    container.innerHTML = '';
    
    // 如果有服務，顯示所有服務
    if (services.length > 0) {
        console.log('開始添加服務行，共', services.length, '個服務');
        services.forEach((service, index) => {
            console.log(`添加服務 ${index + 1}:`, service);
            addServiceRowForWaitingEdit(service.service_id, service.service_name, service.service_price);
        });
    } else {
        console.log('沒有找到服務項目，顯示空行');
        // 如果沒有服務，至少顯示一個空行
        addServiceRowForWaitingEdit();
    }
}

// 載入預約的所有服務項目（從API）
function loadAppointmentServices(appointmentId) {
    console.log('載入預約服務項目:', appointmentId);
    console.log('當前服務列表:', allServicesForWaitingEdit.length, '個服務');
    
    fetch(`/api/appointments/${appointmentId}`)
        .then(response => response.json())
        .then(data => {
            console.log('API返回的預約數據:', data);
            if (data.success && data.appointment) {
                const appointment = data.appointment;
                const services = appointment.services || [];
                
                console.log('找到的服務項目:', services);
                
                // 使用統一的顯示函數
                displayAppointmentServices(services);
            } else {
                console.warn('API返回失敗或沒有預約數據');
                // 如果載入失敗，至少顯示一個空行
                addServiceRowForWaitingEdit();
            }
        })
        .catch(error => {
            console.error('載入預約服務項目失敗:', error);
            // 如果載入失敗，至少顯示一個空行
            addServiceRowForWaitingEdit();
        });
}

// 添加服務項目行
function addServiceRowForWaitingEdit(serviceId = '', serviceName = '', servicePrice = '') {
    const container = document.getElementById('editWaitingServicesContainer');
    if (!container) {
        console.error('找不到 editServicesContainer');
        return;
    }
    
    const rowId = 'service-row-' + Date.now() + '-' + Math.random().toString(36).substr(2, 9);
    const row = document.createElement('div');
    row.className = 'row mb-2 align-items-center service-row';
    row.id = rowId;
    
    console.log('添加服務行 - serviceId:', serviceId, 'serviceName:', serviceName, 'servicePrice:', servicePrice);
    console.log('可用服務列表數量:', allServicesForWaitingEdit.length);
    
    // 創建服務選擇下拉框
    let serviceSelectHtml = '<option value="">請選擇體檢項目</option>';
    allServicesForWaitingEdit.forEach(service => {
        // 匹配服務：可以通過service_id或id匹配
        const matches = (service.service_id == serviceId) || (service.id == serviceId) || 
                       (service.service_name == serviceName);
        const selected = matches ? 'selected' : '';
        if (matches) {
            console.log('找到匹配的服務:', service.service_name, 'service_id:', service.service_id, 'id:', service.id);
        }
        serviceSelectHtml += `<option value="${service.service_id || service.id}" data-price="${service.price || 0}" ${selected}>${service.service_name} - $${service.price || 0}</option>`;
    });
    
    // 如果沒有找到匹配的服務，但提供了serviceName，添加一個選項
    if (serviceName && !allServicesForWaitingEdit.some(s => s.service_id == serviceId || s.id == serviceId || s.service_name == serviceName)) {
        console.log('服務不在列表中，添加自定義選項:', serviceName);
        serviceSelectHtml += `<option value="${serviceId}" data-price="${servicePrice || 0}" selected>${serviceName} - $${servicePrice || 0}</option>`;
    }
    
    row.innerHTML = `
        <div class="col-md-8">
            <select class="form-select service-select" onchange="updateServicePrice(this)">
                ${serviceSelectHtml}
            </select>
        </div>
        <div class="col-md-2">
            <input type="text" class="form-control service-price" placeholder="價格" value="${servicePrice}" readonly>
        </div>
        <div class="col-md-2">
            <button type="button" class="btn btn-sm btn-outline-danger w-100" onclick="removeServiceRowForWaitingEdit('${rowId}')">
                <i class="bi bi-trash"></i> 刪除
            </button>
        </div>
    `;
    
    container.appendChild(row);
}

// 更新服務價格
function updateServicePrice(selectElement) {
    const selectedOption = selectElement.options[selectElement.selectedIndex];
    const price = selectedOption.getAttribute('data-price') || '';
    const row = selectElement.closest('.service-row');
    const priceInput = row.querySelector('.service-price');
    if (priceInput) {
        priceInput.value = price;
    }
}

// 刪除服務項目行
function removeServiceRowForWaitingEdit(rowId) {
    const row = document.getElementById(rowId);
    if (row) {
        row.remove();
    }
    
    // 如果刪除後沒有服務行了，至少保留一個空行
    const container = document.getElementById('editWaitingServicesContainer');
    if (container && container.querySelectorAll('.service-row').length === 0) {
        addServiceRowForWaitingEdit();
    }
}

// 載入會員詳細信息
function loadMemberDetails(memberId) {
    console.log('載入會員詳細信息:', memberId);
    
    fetch(`/api/member/${memberId}`)
        .then(response => response.json())
        .then(data => {
            if (data.success && data.member) {
                const member = data.member;
                
                // 設置會員詳細信息
                document.getElementById('editMemberId').value = member.member_id || '';
                document.getElementById('editMemberStore').value = member.store_id || '';
                document.getElementById('editMemberStatus').value = member.status || '有效';
                document.getElementById('editMemberBirthday').value = member.birthday || '';
                document.getElementById('editIdType').value = member.id_type || '';
                document.getElementById('editMemberOtherPhone').value = member.other_phone || '';
                document.getElementById('editMemberEmail').value = member.email || '';
                document.getElementById('editMemberDistrict').value = member.district || '';
                document.getElementById('editMemberAddress').value = member.address || '';
                document.getElementById('editMemberOccupation').value = member.occupation || '';
                document.getElementById('editMemberSource').value = member.source || '';
                document.getElementById('editMemberSourceNote').value = member.source_note || '';
                document.getElementById('editJoinDate').value = member.join_date || '';
                document.getElementById('editLastPurchaseDate').value = member.last_purchase_date || '';
                document.getElementById('editFollowStaffInput').value = member.follow_staff_name || '';
                document.getElementById('editFollowStaff').value = member.follow_staff || '';
                document.getElementById('editReceivePromo').value = member.receive_promo || '是';
                document.getElementById('editReferrer').value = member.referrer || '';
                
                console.log('會員詳細信息載入完成');
            }
        })
        .catch(error => {
            console.error('載入會員詳細信息失敗:', error);
        });
}

// 保存等候區預約編輯 - 與預約記錄頁面保持一致
function saveWaitingAppointmentEdit() {
    const form = document.getElementById('editWaitingAppointmentForm');
    if (!form || !form.checkValidity()) {
        if (form) form.reportValidity();
        return;
    }
    
    // 檢查性別是否已選擇
    const genderSelect = document.getElementById('editWaitingGenderSelect');
    if (!genderSelect || !genderSelect.value) {
        showMessage('請選擇性別', 'warning');
        return;
    }
    
    const formData = new FormData(form);
    const data = Object.fromEntries(formData.entries());
    
    // 手動添加性別
    data.gender = genderSelect ? genderSelect.value : '';
    
    // 收集所有服務項目
    const services = [];
    const serviceRows = document.querySelectorAll('#editWaitingServicesContainer .service-row');
    serviceRows.forEach(row => {
        const select = row.querySelector('.service-select');
        const priceInput = row.querySelector('.service-price');
        if (select && select.value) {
            const selectedOption = select.options[select.selectedIndex];
            services.push({
                service_id: select.value,
                service_name: selectedOption.textContent.split(' - ')[0],
                service_price: parseFloat(priceInput.value) || 0
            });
        }
    });
    
    // 添加服務項目列表
    if (services.length > 0) {
        data.services = services;
    }
    
    // 計算總服務售價
    const totalServicePrice = services.reduce((sum, s) => sum + (s.service_price || 0), 0);
    data.total_service_price = totalServicePrice;
    
    console.log('發送更新數據:', data);
    
    const appointmentId = data.id;
    if (!appointmentId) {
        showMessage('預約ID不存在', 'error');
        return;
    }
    
    fetch(`/api/appointments/${appointmentId}`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(data)
    })
    .then(response => {
        console.log('API回應狀態:', response.status);
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        return response.json();
    })
    .then(result => {
        console.log('API回應數據:', result);
        if (result.success) {
            // 關閉模態框
            const modal = bootstrap.Modal.getInstance(document.getElementById('editWaitingAppointmentModal'));
            if (modal) {
                modal.hide();
            }
            
            showMessage('預約更新成功', 'success');
            
            // 重新載入等候區數據
            loadWaitingAppointments();
        } else {
            showMessage('更新失敗: ' + (result.error || result.message || '未知錯誤'), 'error');
        }
    })
    .catch(error => {
        console.error('更新等候區預約失敗:', error);
        showMessage('更新失敗: ' + (error.message || '請稍後再試'), 'error');
    });
}

// 獲取狀態徽章樣式
function getStatusBadgeClass(status) {
    const statusClasses = {
        '已預約': 'bg-primary',
        '已通知': 'bg-info',
        '到達': 'bg-warning',
        '完成': 'bg-success',
        '缺席': 'bg-danger',
        '會員取消': 'bg-secondary'
    };
    return statusClasses[status] || 'bg-success';
}

// 全域函數
window.editWaitingAppointment = editWaitingAppointment;
window.addServiceRowForWaitingEdit = addServiceRowForWaitingEdit;
window.removeServiceRowForWaitingEdit = removeServiceRowForWaitingEdit;
window.updateServicePrice = updateServicePrice;
window.saveWaitingAppointmentEdit = saveWaitingAppointmentEdit;

// 設置跟進員工搜尋功能
document.addEventListener('DOMContentLoaded', function() {
    const editSearchFollowStaffBtn = document.getElementById('editSearchFollowStaffBtn');
    if (editSearchFollowStaffBtn) {
        editSearchFollowStaffBtn.addEventListener('click', function() {
            const keyword = document.getElementById('editFollowStaffInput').value.trim();
            if (keyword) {
                searchFollowStaff(keyword, 'editFollowStaffSearchResult', 'editFollowStaff');
            }
        });
    }
});

// 搜尋跟進員工
function searchFollowStaff(keyword, resultId, hiddenInputId) {
    console.log('搜尋跟進員工:', keyword);
    
    fetch(`/api/staff/search?keyword=${encodeURIComponent(keyword)}`)
        .then(response => response.json())
        .then(data => {
            const resultDiv = document.getElementById(resultId);
            resultDiv.innerHTML = '';
            
            if (data.success && data.staff && data.staff.length > 0) {
                data.staff.forEach(staff => {
                    const item = document.createElement('div');
                    item.className = 'list-group-item list-group-item-action';
                    item.style.cursor = 'pointer';
                    item.innerHTML = `
                        <div class="d-flex justify-content-between align-items-center">
                            <div>
                                <strong>${staff.name_zh || staff.name || ''}</strong>
                                ${staff.name_en ? `<br><small class="text-muted">${staff.name_en}</small>` : ''}
                            </div>
                            <small class="text-muted">${staff.staff_id || ''}</small>
                        </div>
                    `;
                    
                    item.addEventListener('click', function() {
                        // 根据不同的模态框设置不同的输入框
                        if (hiddenInputId === 'editFollowStaff') {
                            document.getElementById('editFollowStaffInput').value = staff.name_zh || staff.name || '';
                        } else if (hiddenInputId === 'quickFollowStaff') {
                            document.getElementById('quickFollowStaffInput').value = staff.name_zh || staff.name || '';
                        }
                        document.getElementById(hiddenInputId).value = staff.id;
                        resultDiv.style.display = 'none';
                    });
                    
                    resultDiv.appendChild(item);
                });
                
                resultDiv.style.display = 'block';
            } else {
                resultDiv.innerHTML = '<div class="list-group-item text-muted">找不到相關員工</div>';
                resultDiv.style.display = 'block';
            }
        })
        .catch(error => {
            console.error('搜尋員工失敗:', error);
            const resultDiv = document.getElementById(resultId);
            resultDiv.innerHTML = '<div class="list-group-item text-danger">搜尋失敗</div>';
            resultDiv.style.display = 'block';
        });
}

// 顯示消息
function showMessage(message, type = 'info') {
    // 使用 Bootstrap 的 alert 組件
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type === 'error' ? 'danger' : type} alert-dismissible fade show`;
    alertDiv.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    // 插入到頁面頂部
    const container = document.querySelector('.container-fluid');
    container.insertBefore(alertDiv, container.firstChild);
    
    // 3秒後自動消失
    setTimeout(() => {
        if (alertDiv.parentNode) {
            alertDiv.remove();
        }
    }, 3000);
}

// 打開等待區域狀態更新模态框
function openWaitingStatusUpdateModal(appointmentId) {
    console.log('openWaitingStatusUpdateModal called with appointmentId:', appointmentId);
    const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
    if (!appointment) {
        console.error('Appointment not found:', appointmentId);
        return;
    }
    
    console.log('找到預約資料:', appointment);
    
    // 設定 Modal 資料
    document.getElementById('updateWaitingStatusAppointmentId').value = appointmentId;
    document.getElementById('updateWaitingStatusCurrentStatus').textContent = appointment.status || '無';
    document.getElementById('updateWaitingStatusSelect').value = appointment.status || '到達';
    
    console.log('Modal資料已設定:', {
        appointmentId,
        currentStatus: appointment.status || '無',
        selectedStatus: appointment.status || '到達'
    });
    
    // 初始化房間和員工欄位
    toggleWaitingRoomStaffFields();
    
    // 顯示 Modal
    const modalElement = document.getElementById('updateWaitingStatusModal');
    if (modalElement) {
        const modal = new bootstrap.Modal(modalElement);
        modal.show();
        console.log('Modal已顯示');
        
        // 延迟执行员工预选，确保模态框完全显示且员工数据已加载
        setTimeout(() => {
            // 如果状态需要显示员工字段，重新加载并预选员工
            const selectedStatus = document.getElementById('updateWaitingStatusSelect').value;
            if (selectedStatus === '到達' || selectedStatus === '已會面' || selectedStatus === '完成' || selectedStatus === '進行中') {
                const appointmentId = document.getElementById('updateWaitingStatusAppointmentId').value;
                const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
                
                if (appointment) {
                    // 重新加载员工数据并预选
                    loadWaitingStaffForStatusUpdate();
                }
            }
        }, 300);
    } else {
        console.error('找不到Modal元素');
    }
}

// 全域函數
window.openWaitingStatusUpdateModal = openWaitingStatusUpdateModal;

// 切換等待區域房間和員工欄位顯示
function toggleWaitingRoomStaffFields() {
    const statusSelect = document.getElementById('updateWaitingStatusSelect');
    const roomStaffFields = document.getElementById('waitingRoomStaffFields');
    
    if (statusSelect && roomStaffFields) {
        const selectedStatus = statusSelect.value;
        if (selectedStatus === '到達' || selectedStatus === '已會面' || selectedStatus === '完成' || selectedStatus === '進行中') {
            roomStaffFields.style.display = 'block';
            // 載入房間和員工數據
            loadWaitingRoomsForStatusUpdate();
            loadWaitingStaffForStatusUpdate();
        } else {
            roomStaffFields.style.display = 'none';
        }
    }
}

// 全域函數
window.toggleWaitingRoomStaffFields = toggleWaitingRoomStaffFields;

// 載入等待區域狀態更新的房間數據
function loadWaitingRoomsForStatusUpdate() {
    fetch('/api/rooms')
        .then(response => response.json())
        .then(data => {
            if (data.success && data.data) {
                const roomSelect = document.getElementById('updateWaitingStatusRoomSelect');
                roomSelect.innerHTML = '<option value="">請選擇房間</option>';
                
                data.data.forEach(room => {
                    const option = document.createElement('option');
                    option.value = room.id;
                    option.textContent = room.room_name;
                    roomSelect.appendChild(option);
                });
            }
        })
        .catch(error => {
            console.error('載入房間數據失敗:', error);
        });
}

// 載入等待區域狀態更新的員工數據（只顯示consult職位）
function loadWaitingStaffForStatusUpdate() {
    fetch('/api/staff/search_by_position?position=consult')
        .then(response => response.json())
        .then(data => {
            if (data.success && data.data) {
                const staffSelect = document.getElementById('updateWaitingStatusStaffSelect');
                
                // 多选下拉框不需要"请选择员工"这个选项
                staffSelect.innerHTML = '';
                
                if (data.data.length === 0) {
                    // 如果没有consult员工，显示提示
                    const option = document.createElement('option');
                    option.value = '';
                    option.textContent = '暫無consult，請先添加consult職位的員工';
                    option.disabled = true;
                    option.style.color = '#dc3545';
                    staffSelect.appendChild(option);
                    console.warn('⚠️ 沒有找到consult職位的員工');
                } else {
                    data.data.forEach(staff => {
                        const option = document.createElement('option');
                        option.value = staff.id;
                        // 只显示名字，不显示代码前缀
                        option.textContent = (staff.name_zh || staff.name_en || staff.name || '').trim();
                        staffSelect.appendChild(option);
                    });
                }
                
                // 如果有當前員工，預選它（支持多選）
                const appointmentId = document.getElementById('updateWaitingStatusAppointmentId').value;
                const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
                console.log('找到預約資料:', appointment);
                console.log('預約的staff_ids:', appointment?.staff_ids);
                console.log('預約的staff_id:', appointment?.staff_id);
                
                // 优先使用 staff_ids 数组（多员工），否则使用 staff_id
                if (appointment) {
                    let staffIdsToSelect = [];
                    if (appointment.staff_ids && Array.isArray(appointment.staff_ids) && appointment.staff_ids.length > 0) {
                        // 如果有多个员工，全部选中
                        staffIdsToSelect = appointment.staff_ids.map(id => String(id)); // 转换为字符串
                        console.log('預選多員工IDs (已轉換為字符串):', staffIdsToSelect);
                    } else if (appointment.staff_id) {
                        staffIdsToSelect = [String(appointment.staff_id)]; // 转换为字符串
                        console.log('預選單員工ID (已轉換為字符串):', staffIdsToSelect);
                    }
                    
                    // 设置多选
                    if (staffIdsToSelect.length > 0) {
                        console.log('開始設置多選，需要選中的IDs:', staffIdsToSelect);
                        staffIdsToSelect.forEach(staffId => {
                            // 使用严格比较，但先转换为字符串
                            const staffIdStr = String(staffId);
                            const option = Array.from(staffSelect.options).find(opt => String(opt.value) === staffIdStr);
                            if (option) {
                                option.selected = true;
                                console.log('已選中員工:', option.textContent, 'ID:', option.value);
                            } else {
                                console.warn('找不到員工選項，ID:', staffIdStr, '所有可用選項:', Array.from(staffSelect.options).map(opt => ({value: opt.value, text: opt.textContent})));
                            }
                        });
                        console.log('最終選中的員工數量:', staffSelect.selectedOptions.length);
                    }
                }
            }
        })
        .catch(error => {
            console.error('載入員工數據失敗:', error);
        });
}

// 保存等待區域狀態更新
function saveWaitingStatusUpdate() {
    console.log('saveWaitingStatusUpdate called');
    const appointmentId = document.getElementById('updateWaitingStatusAppointmentId').value;
    const newStatus = document.getElementById('updateWaitingStatusSelect').value;
    const roomId = document.getElementById('updateWaitingStatusRoomSelect').value;
    const staffSelect = document.getElementById('updateWaitingStatusStaffSelect');
    
    // 获取多选的员工
    const selectedStaffIds = staffSelect ? Array.from(staffSelect.selectedOptions).map(option => option.value) : [];
    
    console.log('更新資料:', {
        appointmentId,
        newStatus,
        roomId,
        staffIds: selectedStaffIds
    });
    
    // 驗證必填欄位
    if (!newStatus) {
        alert('請選擇新狀態');
        return;
    }
    
    // 房間和員工變成可選的，不再強制驗證
    console.log('房間和員工為可選欄位，不進行強制驗證');
    
    const updateData = {
        status: newStatus
    };
    
    // 如果有選擇房間，則包含在更新資料中
    if (roomId) {
        updateData.room_id = roomId;
    }
    // 如果有選擇員工，則包含在更新資料中（支持多选）
    if (selectedStaffIds.length > 0) {
        if (selectedStaffIds.length === 1) {
            updateData.staff_id = selectedStaffIds[0];  // 单个员工保持兼容
        } else {
            updateData.staff_ids = selectedStaffIds;  // 多个员工使用数组
        }
    }
    
    console.log('發送更新資料:', updateData);
    
    fetch(`/api/appointments/${appointmentId}`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(updateData)
    })
    .then(response => {
        console.log('API回應狀態:', response.status);
        return response.json();
    })
    .then(data => {
        console.log('API回應資料:', data);
        if (data.success) {
            // 關閉 modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('updateWaitingStatusModal'));
            if (modal) {
                modal.hide();
            }
            
            // 根據新狀態進行特殊處理
            if (newStatus === '到達') {
                showMessage('狀態更新成功！正在創建發票...', 'success');
                // 設置到達時也自動創建發票（和開單按鈕功能一樣）
                processToBilling(appointmentId);
            } else if (newStatus === '完成') {
                showMessage('狀態更新成功！正在創建發票...', 'success');
                // ✅ 使用相同的开单逻辑（包含服务项目和套票扣减）
                processToBilling(appointmentId);
            } else {
                showMessage('狀態更新成功！預約已移動到預約記錄頁面', 'success');
                // 如果狀態不是"到達"，則從等候區移除
                if (newStatus !== '到達') {
                    // 可以選擇跳轉到預約記錄頁面
                    if (confirm('是否要查看預約記錄頁面？')) {
                        window.location.href = '/appointment_records';
                    }
                }
            }
            
            // 重新載入等候區資料
            loadWaitingAppointments();
        } else {
            showMessage('更新失敗: ' + (data.message || '未知錯誤'), 'error');
        }
    })
    .catch(error => {
        console.error('更新狀態失敗:', error);
        showMessage('更新失敗，請稍後再試', 'error');
    });
}

// 全域函數
window.openEditNotesModal = openEditNotesModal;
window.saveEditNotes = saveEditNotes;
window.saveWaitingStatusUpdate = saveWaitingStatusUpdate;
window.saveWaitingAppointmentAndCreateMember = saveWaitingAppointmentAndCreateMember;

// 新增會員&更新功能
function saveWaitingAppointmentAndCreateMember() {
    console.log('新增會員&更新');
    
    const appointmentId = document.getElementById('editWaitingAppointmentId').value;
    const idNumber = document.getElementById('editIdNumber').value.trim();
    
    if (!idNumber) {
        alert('請填寫證件號碼');
        return;
    }
    
    // 檢查證件號碼是否已存在
    fetch(`/api/members/search?field=id_number&keyword=${encodeURIComponent(idNumber)}`)
        .then(response => response.json())
        .then(data => {
            if (data.success && data.members && data.members.length > 0) {
                alert('證件號碼已存在，無法新增會員');
                return;
            }
            
            // 證件號碼不存在，可以新增會員
            createNewMemberAndUpdateAppointment(appointmentId);
        })
        .catch(error => {
            console.error('檢查證件號碼失敗:', error);
            alert('檢查證件號碼失敗，請稍後再試');
        });
}

// 創建新會員並更新預約
function createNewMemberAndUpdateAppointment(appointmentId) {
    console.log('創建新會員並更新預約');
    
    // 收集會員資料
    const nameZhElement = document.getElementById('editMemberName');
    const nameEnElement = document.getElementById('editMemberNameEn');
    const genderElement = document.getElementById('editGenderSelect'); // 性别是select元素，不是radio
    
    // 調試：檢查元素是否存在
    console.log('🔍 檢查會員資料元素:');
    console.log('  - editMemberName 元素:', nameZhElement);
    console.log('  - editMemberName 值:', nameZhElement ? nameZhElement.value : '元素不存在');
    console.log('  - editMemberNameEn 元素:', nameEnElement);
    console.log('  - editMemberNameEn 值:', nameEnElement ? nameEnElement.value : '元素不存在');
    console.log('  - editGenderSelect 元素:', genderElement);
    console.log('  - editGenderSelect 值:', genderElement ? genderElement.value : '元素不存在');
    
    const memberData = {
        status: document.getElementById('editMemberStatus')?.value || '有效',
        member_id: document.getElementById('editMemberId')?.value.trim() || '',
        name_zh: nameZhElement ? nameZhElement.value.trim() : '',
        name_en: nameEnElement ? nameEnElement.value.trim() : '',
        gender: genderElement ? genderElement.value : '',
        birthday: document.getElementById('editMemberBirthday')?.value || '',
        id_type: document.getElementById('editIdType')?.value || '',
        id_number: document.getElementById('editIdNumber')?.value.trim() || '',
        phone: document.getElementById('editMemberPhone')?.value.trim() || '',
        other_phone: document.getElementById('editMemberOtherPhone')?.value.trim() || '',
        email: document.getElementById('editMemberEmail')?.value.trim() || '',
        address: document.getElementById('editMemberAddress')?.value.trim() || '',
        district: document.getElementById('editMemberDistrict')?.value || '',
        occupation: document.getElementById('editMemberOccupation')?.value.trim() || '',
        store_id: document.getElementById('editMemberStore')?.value || '',
        source: document.getElementById('editMemberSource')?.value.trim() || '',
        source_note: document.getElementById('editMemberSourceNote')?.value.trim() || '',
        join_date: document.getElementById('editJoinDate')?.value || new Date().toISOString().split('T')[0],
        last_purchase_date: document.getElementById('editLastPurchaseDate')?.value || '',
        follow_staff: document.getElementById('editFollowStaff')?.value || '',
        receive_promo: document.getElementById('editReceivePromo')?.value || '',
        referrer: document.getElementById('editReferrer')?.value.trim() || ''
    };
    
    console.log('📋 收集的會員資料:', memberData);
    console.log('📋 name_zh:', memberData.name_zh, '類型:', typeof memberData.name_zh, '長度:', memberData.name_zh ? memberData.name_zh.length : 0);
    console.log('📋 gender:', memberData.gender, '類型:', typeof memberData.gender, '長度:', memberData.gender ? memberData.gender.length : 0);
    
    // 驗證必填欄位
    if (!memberData.name_zh || memberData.name_zh.trim() === '') {
        console.error('❌ 驗證失敗: 姓名為空');
        console.error('  - name_zh 原始值:', nameZhElement ? nameZhElement.value : '元素不存在');
        console.error('  - name_zh trim後:', memberData.name_zh);
        alert('請填寫會員姓名(中文)');
        return;
    }
    
    if (!memberData.gender || memberData.gender.trim() === '') {
        console.error('❌ 驗證失敗: 性別為空');
        console.error('  - editGenderSelect 元素:', genderElement);
        console.error('  - editGenderSelect 值:', genderElement ? genderElement.value : '元素不存在');
        alert('請選擇會員性別');
        return;
    }
    
    // 如果會員編號為空，先獲取自動生成的編號
    if (!memberData.member_id) {
        console.log('會員編號為空，獲取自動生成的編號');
        fetch('/api/members/next_id')
            .then(response => response.json())
            .then(data => {
                // 放寬條件：只要拿到 next_id 即可
                if ((data.success === true || typeof data.success === 'undefined') && data.next_id) {
                    memberData.member_id = data.next_id;
                    console.log('自動生成的會員編號:', data.next_id);
                    // 更新輸入框顯示
                    document.getElementById('editMemberId').value = data.next_id;
                    // 繼續創建會員
                    createMemberWithData(memberData, appointmentId);
                } else {
                    alert('無法獲取會員編號，請稍後再試');
                }
            })
            .catch(error => {
                console.error('獲取會員編號失敗:', error);
                alert('獲取會員編號失敗，請稍後再試');
            });
    } else {
        // 會員編號已填寫，直接創建會員
        createMemberWithData(memberData, appointmentId);
    }
}

// 使用會員資料創建會員
function createMemberWithData(memberData, appointmentId) {
    console.log('創建會員，資料:', memberData);
    
    fetch('/api/members', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(memberData)
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            console.log('會員創建成功:', data);
            
            // 显示成功消息，包含会员编号
            const createdMemberId = data.member_id || memberData.member_id;
            showMessage(`✅ 會員新增成功！會員編號：${createdMemberId}`, 'success');
            
            // 更新預約信息，使用創建的會員編號
            updateAppointmentWithMemberInfo(appointmentId, createdMemberId);
        } else {
            alert('新增會員失敗: ' + (data.error || '未知錯誤'));
        }
    })
    .catch(error => {
        console.error('新增會員失敗:', error);
        alert('新增會員失敗: ' + error.message);
    });
}

// 更新預約信息
function updateAppointmentWithMemberInfo(appointmentId, memberId) {
    console.log('更新預約信息:', appointmentId, memberId);
    
    const appointmentData = {
        room_id: document.getElementById('editWaitingRoomSelect').value,
        staff_id: document.getElementById('editWaitingStaffSelect').value,
        member_id: memberId,
        customer_name: document.getElementById('editMemberName').value.trim(),
        customer_phone: document.getElementById('editMemberPhone').value.trim(),
        gender: document.querySelector('input[name="editMemberGender"]:checked')?.value || '',
        id_number: document.getElementById('editIdNumber').value.trim(),
        // 添加更多详细信息（只包含appointments表中存在的字段）
        birthday: document.getElementById('editMemberBirthday').value,
        id_type: document.getElementById('editIdType').value,
        other_phone: document.getElementById('editMemberOtherPhone').value.trim(),
        district: document.getElementById('editMemberDistrict').value,
        occupation: document.getElementById('editMemberOccupation').value.trim(),
        source: document.getElementById('editMemberSource').value.trim(),
        source_note: document.getElementById('editMemberSourceNote').value.trim(),
        join_date: document.getElementById('editJoinDate').value,
        last_purchase_date: document.getElementById('editLastPurchaseDate').value,
        follow_staff: document.getElementById('editFollowStaff').value,
        receive_promo: document.getElementById('editReceivePromo').value,
        referrer: document.getElementById('editReferrer').value.trim()
    };
    
    fetch(`/api/appointments/${appointmentId}`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(appointmentData)
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            // 關閉 modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('editWaitingAppointmentModal'));
            if (modal) {
                modal.hide();
            }
            
            showMessage('會員新增成功且預約已更新！', 'success');
            
            // 重新載入等候區資料
            loadWaitingAppointments();
        } else {
            alert('更新預約失敗: ' + (data.error || '未知錯誤'));
        }
    })
    .catch(error => {
        console.error('更新預約失敗:', error);
        alert('更新預約失敗: ' + error.message);
    });
}

// 從等待區域預約自動創建發票 - 快速版本
function createBillingFromWaitingAppointment(appointmentId) {
    console.log('快速創建發票:', appointmentId);
    
    fetch('/api/billing/quick_create', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            appointment_id: appointmentId
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            showMessage('發票創建成功！', 'success');
            // 重新載入等候區數據
            loadWaitingAppointments();
        } else {
            showMessage('發票創建失敗: ' + (data.message || '未知錯誤'), 'error');
        }
    })
    .catch(error => {
        console.error('創建發票失敗:', error);
        showMessage('創建發票失敗，請稍後再試', 'error');
    });
}

// 打開快捷新增會員模態框
function openQuickAddMemberModal(appointmentId) {
    console.log('打開快捷新增會員模態框:', appointmentId);
    
    const appointment = allWaitingAppointments.find(a => a.id == appointmentId);
    if (!appointment) {
        showMessage('找不到預約數據', 'error');
        return;
    }
    
    // 调试：打印预约对象的所有字段
    console.log('🔍 预约对象所有字段:', appointment);
    console.log('🔍 预约英文姓名相关字段:', {
        name_en: appointment.name_en,
        customer_name_en: appointment.customer_name_en,
        NameEn: appointment.NameEn,
        Name_EN: appointment.Name_EN,
        name_EN: appointment.name_EN,
        member_name_en: appointment.member_name_en,
        name_en_final: appointment.name_en_final
    });
    
    // 設置預約ID
    document.getElementById('quickAddMemberAppointmentId').value = appointmentId;
    
    // 從預約信息中預填表單
    if (appointment.customer_name) {
        document.getElementById('quickMemberName').value = appointment.customer_name;
    }
    // 填充英文姓名（支持多个可能的字段名）
    let nameEn = appointment.name_en || appointment.customer_name_en || appointment.NameEn || appointment.Name_EN || appointment.name_EN || appointment.member_name_en || appointment.name_en_final || '';
    console.log('🔍 提取的英文姓名:', nameEn, '来自字段:', 
        appointment.name_en ? 'name_en' :
        appointment.customer_name_en ? 'customer_name_en' :
        appointment.NameEn ? 'NameEn' :
        appointment.Name_EN ? 'Name_EN' :
        appointment.name_EN ? 'name_EN' :
        appointment.member_name_en ? 'member_name_en' :
        appointment.name_en_final ? 'name_en_final' : '无');
    
    // 如果预约记录中没有英文姓名，但有member_id，尝试从会员信息获取
    if (!nameEn && appointment.member_id && appointment.member_name_en) {
        console.log('🔍 预约记录中没有英文姓名，尝试从会员信息获取，member_id:', appointment.member_id);
        nameEn = appointment.member_name_en;
        console.log('✅ 从会员信息中获取英文姓名:', nameEn);
    }
    
    if (nameEn) {
        const nameEnInput = document.getElementById('quickMemberNameEn');
        if (nameEnInput) {
            nameEnInput.value = nameEn;
            console.log('✅ 從預約信息填充英文姓名:', nameEn);
            
            // 延迟多次设置，防止被其他清空操作覆盖
            const savedNameEn = nameEn;
            const retryFillNameEn = () => {
                if (nameEnInput.value !== savedNameEn && savedNameEn) {
                    console.log('⚠️ 英文姓名被清空，重新填充...', savedNameEn);
                    nameEnInput.value = savedNameEn;
                    nameEnInput.dispatchEvent(new Event('input', { bubbles: true }));
                    nameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
                }
            };
            setTimeout(retryFillNameEn, 100);
            setTimeout(retryFillNameEn, 300);
            setTimeout(retryFillNameEn, 500);
        } else {
            console.warn('⚠️ 找不到英文姓名輸入框 (quickMemberNameEn)');
        }
    } else {
        console.warn('⚠️ 预约对象中没有找到英文姓名字段，预约ID:', appointmentId);
        console.warn('⚠️ 预约信息:', {
            customer_name: appointment.customer_name,
            member_id: appointment.member_id,
            id_number: appointment.id_number
        });
    }
    if (appointment.customer_phone) {
        document.getElementById('quickMemberPhone').value = appointment.customer_phone;
    }
    if (appointment.gender) {
        const genderRadio = document.querySelector(`input[name="quickMemberGender"][value="${appointment.gender}"]`);
        if (genderRadio) {
            genderRadio.checked = true;
        }
    }
    if (appointment.id_number || appointment.appointment_id_number) {
        const idNumber = appointment.id_number || appointment.appointment_id_number;
        document.getElementById('quickIdNumber').value = idNumber;
        
        // 如果有证件类型，自动检查身份证号码并填充英文姓名
        const idType = appointment.id_type || document.getElementById('quickIdType').value || '香港身份證';
        if (idType && idType !== '請選擇') {
            document.getElementById('quickIdType').value = idType;
            // 立即检查身份证号码，尝试填充英文姓名
            console.log('🔍 预约有身份证号码，立即检查并填充会员信息:', idNumber, idType);
            setTimeout(() => checkIdNumberForQuickMember(), 300);
        } else {
            // 如果没有证件类型，延迟检查（等待用户选择证件类型）
            console.log('🔍 预约有身份证号码，等待用户选择证件类型后检查');
        }
    }
    
    // ✅ 填充出生日期（從預約記錄中獲取）
    if (appointment.birthday) {
        const birthdayInput = document.getElementById('quickMemberBirthday');
        if (birthdayInput) {
            birthdayInput.value = appointment.birthday;
            console.log('✅ 從預約記錄填充出生日期:', appointment.birthday);
        }
    }
    
    // 設置加入日期為今天
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('quickJoinDate').value = today;
    
    // 載入分店列表
    loadStoresForQuickMember();
    
    // 載入下一個會員編號（如果身份证不存在，会使用这个）
    loadNextMemberIdForQuick();
    
    // 顯示模態框
    const modal = new bootstrap.Modal(document.getElementById('quickAddMemberModal'));
    modal.show();
}

// 檢查身份證號碼，如果已存在則調用既有會員資料
function checkIdNumberForQuickMember() {
    const idNumber = document.getElementById('quickIdNumber').value.trim();
    const idType = document.getElementById('quickIdType').value;
    
    if (!idNumber) {
        return;
    }
    
    if (!idType) {
        showMessage('請先選擇證件類別', 'warning');
        return;
    }
    
    // 顯示檢查中提示
    const idNumberField = document.getElementById('quickIdNumber');
    const originalBorder = idNumberField.style.border;
    idNumberField.style.border = '2px solid #ffc107';
    
    // 查詢會員
    console.log('🔍 正在搜索会员，id_type:', idType, 'id_number:', idNumber);
    fetch(`/api/members/search?id_type=${encodeURIComponent(idType)}&id_number=${encodeURIComponent(idNumber)}`)
        .then(response => response.json())
        .then(data => {
            idNumberField.style.border = originalBorder;
            console.log('🔍 会员搜索API返回结果:', data);
            
            if (data.success && data.members && data.members.length > 0) {
                // 找到匹配的會員，自動填充資料
                const member = data.members[0];
                console.log('✅ 找到既有會員資料:', member);
                console.log('🔍 会员英文姓名字段:', {
                    name_en: member.name_en,
                    nameEn: member.nameEn,
                    NameEn: member.NameEn,
                    Name_EN: member.Name_EN,
                    name_EN: member.name_EN
                });
                
                // 填充會員信息
                if (member.member_id) {
                    document.getElementById('quickMemberId').value = member.member_id;
                }
                if (member.member_name || member.name_zh) {
                    document.getElementById('quickMemberName').value = member.member_name || member.name_zh || '';
                }
                // 填充英文姓名（支持多个可能的字段名）
                const nameEn = member.name_en || member.nameEn || member.NameEn || member.Name_EN || member.name_EN || '';
                if (nameEn) {
                    const nameEnInput = document.getElementById('quickMemberNameEn');
                    if (nameEnInput) {
                        nameEnInput.value = nameEn;
                        // 触发事件，确保其他依赖此字段的代码能够响应
                        nameEnInput.dispatchEvent(new Event('input', { bubbles: true }));
                        nameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
                        console.log('✅ 已填充英文姓名:', nameEn, '到字段:', nameEnInput.id);
                        
                        // 延迟多次设置，防止被其他清空操作覆盖（Modal显示时会清空表单）
                        const savedNameEn = nameEn;
                        const retryFillNameEn = () => {
                            if (nameEnInput.value !== savedNameEn && savedNameEn) {
                                console.log('⚠️ 英文姓名被清空，重新填充...', savedNameEn);
                                nameEnInput.value = savedNameEn;
                                nameEnInput.dispatchEvent(new Event('input', { bubbles: true }));
                                nameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
                            }
                        };
                        setTimeout(retryFillNameEn, 100);
                        setTimeout(retryFillNameEn, 300);
                        setTimeout(retryFillNameEn, 500);

                        // 监听input事件，如果值被清空则重新填充
                        const fillListenerNameEn = () => {
                            if (nameEnInput.value !== savedNameEn && savedNameEn) {
                                console.log('⚠️ 英文姓名被手動清空，重新填充...', savedNameEn);
                                nameEnInput.value = savedNameEn;
                                nameEnInput.dispatchEvent(new Event('change', { bubbles: true }));
                            }
                        };
                        nameEnInput.addEventListener('input', fillListenerNameEn, { once: false });
                        const modal = document.getElementById('quickAddMemberModal');
                        if (modal) {
                            const removeListenerNameEn = () => {
                                nameEnInput.removeEventListener('input', fillListenerNameEn);
                                modal.removeEventListener('hidden.bs.modal', removeListenerNameEn);
                            };
                            modal.addEventListener('hidden.bs.modal', removeListenerNameEn);
                        }
                    } else {
                        console.warn('⚠️ 找不到英文姓名輸入框 (quickMemberNameEn)');
                    }
                } else {
                    console.warn('⚠️ 会员对象中没有英文姓名，member:', member);
                }
                if (member.gender) {
                    const genderRadio = document.querySelector(`input[name="quickMemberGender"][value="${member.gender}"]`);
                    if (genderRadio) {
                        genderRadio.checked = true;
                    }
                }
                if (member.birthday) {
                    document.getElementById('quickMemberBirthday').value = member.birthday;
                }
                if (member.phone) {
                    document.getElementById('quickMemberPhone').value = member.phone;
                }
                if (member.store_id) {
                    document.getElementById('quickMemberStore').value = member.store_id;
                }
                if (member.other_phone) {
                    document.getElementById('quickMemberOtherPhone').value = member.other_phone || '';
                }
                if (member.email) {
                    document.getElementById('quickMemberEmail').value = member.email || '';
                }
                if (member.district) {
                    document.getElementById('quickMemberDistrict').value = member.district || '';
                }
                if (member.address) {
                    document.getElementById('quickMemberAddress').value = member.address || '';
                }
                if (member.occupation) {
                    document.getElementById('quickMemberOccupation').value = member.occupation || '';
                }
                if (member.source) {
                    document.getElementById('quickMemberSource').value = member.source || '';
                }
                if (member.source_note) {
                    document.getElementById('quickMemberSourceNote').value = member.source_note || '';
                }
                if (member.last_purchase_date) {
                    document.getElementById('quickLastPurchaseDate').value = member.last_purchase_date || '';
                }
                if (member.follow_staff) {
                    document.getElementById('quickFollowStaff').value = member.follow_staff || '';
                    // 如果有跟進員工，可以嘗試載入員工名稱顯示
                    if (member.follow_staff_name) {
                        document.getElementById('quickFollowStaffInput').value = member.follow_staff_name || '';
                    }
                }
                if (member.receive_promo) {
                    document.getElementById('quickReceivePromo').value = member.receive_promo || '是';
                }
                if (member.referrer) {
                    document.getElementById('quickReferrer').value = member.referrer || '';
                }
                if (member.notes) {
                    document.getElementById('quickMemberNotes').value = member.notes || '';
                }
                
                showMessage(`✅ 已找到既有會員資料，會員編號：${member.member_id}`, 'success');
            } else {
                // 未找到，保持自動生成的會員編號
                console.log('未找到既有會員，將使用自動生成的會員編號');
                loadNextMemberIdForQuick();
            }
        })
        .catch(error => {
            idNumberField.style.border = originalBorder;
            console.error('檢查身份證號碼失敗:', error);
        });
}

// 載入分店列表用於快捷新增會員
function loadStoresForQuickMember() {
    fetch('/api/stores')
        .then(response => response.json())
        .then(data => {
            const storeSelect = document.getElementById('quickMemberStore');
            if (!storeSelect) {
                console.error('找不到 quickMemberStore 元素');
                return;
            }
            
            storeSelect.innerHTML = '<option value="">請選擇分店</option>';
            
            // 處理不同的API響應格式
            let stores = [];
            if (data.success) {
                if (data.stores && Array.isArray(data.stores)) {
                    stores = data.stores;
                } else if (data.data && Array.isArray(data.data)) {
                    stores = data.data;
                }
            }
            
            console.log('載入分店數據:', stores);
            
            stores.forEach(store => {
                const option = document.createElement('option');
                option.value = store.id || store.store_id;
                // 處理不同的字段名稱：store_name, name, storeName
                const storeName = store.store_name || store.name || store.storeName || '';
                option.textContent = storeName;
                storeSelect.appendChild(option);
            });
            
            console.log('分店選項已載入，共', stores.length, '個分店');
            
            // 嘗試設置用戶的分店
            fetch('/api/my_store')
                .then(response => response.json())
                .then(storeData => {
                    if (storeData.success && storeData.store_id) {
                        storeSelect.value = storeData.store_id;
                        console.log('已設置用戶分店:', storeData.store_id);
                    }
                })
                .catch(err => console.warn('獲取用戶分店失敗:', err));
        })
        .catch(error => {
            console.error('載入分店數據失敗:', error);
            const storeSelect = document.getElementById('quickMemberStore');
            if (storeSelect) {
                storeSelect.innerHTML = '<option value="">載入分店失敗，請刷新頁面</option>';
            }
        });
}

// 載入下一個會員編號
function loadNextMemberIdForQuick() {
    fetch('/api/members/next_id')
        .then(response => response.json())
        .then(data => {
            if (data.next_id) {
                document.getElementById('quickMemberId').value = data.next_id;
            }
        })
        .catch(error => {
            console.error('載入會員編號失敗:', error);
        });
}

// 保存快捷新增會員
function saveQuickAddMember() {
    const form = document.getElementById('quickAddMemberForm');
    if (!form.checkValidity()) {
        form.reportValidity();
        return;
    }
    
    const appointmentId = document.getElementById('quickAddMemberAppointmentId').value;
    const memberData = {
        member_id: document.getElementById('quickMemberId').value.trim() || null,
        store_id: document.getElementById('quickMemberStore').value,
        status: document.getElementById('quickMemberStatus').value,
        name_zh: document.getElementById('quickMemberName').value.trim(),
        name_en: document.getElementById('quickMemberNameEn').value.trim() || null,
        gender: document.querySelector('input[name="quickMemberGender"]:checked')?.value || '',
        birthday: document.getElementById('quickMemberBirthday').value || null,
        id_type: document.getElementById('quickIdType').value || null,
        id_number: document.getElementById('quickIdNumber').value.trim() || null,
        phone: document.getElementById('quickMemberPhone').value.trim(),
        other_phone: document.getElementById('quickMemberOtherPhone').value.trim() || null,
        email: document.getElementById('quickMemberEmail').value.trim() || null,
        district: document.getElementById('quickMemberDistrict')?.value || null,
        address: document.getElementById('quickMemberAddress')?.value.trim() || null,
        occupation: document.getElementById('quickMemberOccupation')?.value.trim() || null,
        source: document.getElementById('quickMemberSource')?.value.trim() || null,
        source_note: document.getElementById('quickMemberSourceNote')?.value.trim() || null,
        last_purchase_date: document.getElementById('quickLastPurchaseDate')?.value || null,
        follow_staff: document.getElementById('quickFollowStaff')?.value || null,
        receive_promo: document.getElementById('quickReceivePromo')?.value || null,
        referrer: document.getElementById('quickReferrer')?.value.trim() || null,
        notes: document.getElementById('quickMemberNotes')?.value.trim() || null,
        join_date: document.getElementById('quickJoinDate').value
    };
    
    // 顯示載入狀態
    const saveBtn = document.querySelector('#quickAddMemberModal .btn-primary');
    const originalText = saveBtn.innerHTML;
    saveBtn.innerHTML = '<i class="bi bi-hourglass-split spinning"></i> 新增中...';
    saveBtn.disabled = true;
    
    fetch('/api/members', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(memberData)
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            const createdMemberId = data.member_id;
            showMessage(`✅ 會員新增成功！會員編號：${createdMemberId}`, 'success');
            
            // 關閉模態框
            const modal = bootstrap.Modal.getInstance(document.getElementById('quickAddMemberModal'));
            if (modal) {
                modal.hide();
            }
            
            // 更新預約信息，關聯新創建的會員，同時更新英文名字
            // 使用表單中輸入的英文名字（memberData.name_en），避免再次查詢
            const nameEn = (memberData.name_en && memberData.name_en.trim()) || null;
            updateAppointmentMemberId(appointmentId, createdMemberId, nameEn);
        } else {
            showMessage('新增會員失敗: ' + (data.error || '未知錯誤'), 'error');
        }
    })
    .catch(error => {
        console.error('新增會員失敗:', error);
        showMessage('新增會員失敗: ' + error.message, 'error');
    })
    .finally(() => {
        // 恢復按鈕狀態
        saveBtn.innerHTML = originalText;
        saveBtn.disabled = false;
    });
}

// 更新預約的會員編號
// nameEn: 可選，如果提供則同時更新預約的name_en字段；如果不提供則查詢會員信息獲取
function updateAppointmentMemberId(appointmentId, memberId, nameEn = null) {
    console.log('更新預約會員編號:', appointmentId, memberId, '英文姓名:', nameEn);
    
    // 如果沒有提供nameEn，嘗試從會員信息中獲取
    const updatePromise = nameEn !== null 
        ? Promise.resolve(nameEn)
        : fetch(`/api/member/${memberId}`)
            .then(response => response.json())
            .then(memberData => {
                if (memberData.success && memberData.member) {
                    const member = memberData.member;
                    const fetchedNameEn = member.name_en || null;
                    console.log('✅ 從會員信息中獲取到英文姓名:', fetchedNameEn);
                    return fetchedNameEn;
                } else {
                    console.warn('獲取會員信息失敗，僅更新member_id:', memberData.error);
                    return null;
                }
            })
            .catch(error => {
                console.error('獲取會員信息失敗:', error);
                return null;
            });
    
    updatePromise.then(finalNameEn => {
        // 構建更新數據，同時更新member_id和name_en
        const updateData = {
            member_id: memberId
        };
        
        // 如果獲取到英文姓名，一併更新
        if (finalNameEn) {
            updateData.name_en = finalNameEn;
            console.log('✅ 將同時更新預約的name_en字段:', finalNameEn);
        }
        
        // 更新預約記錄
        return fetch(`/api/appointments/${appointmentId}`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(updateData)
        });
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            console.log('✅ 預約記錄更新成功（包括member_id和name_en）');
            // 重新載入等候區資料
            loadWaitingAppointments();
        } else {
            console.error('更新預約會員編號失敗:', data.error);
        }
    })
    .catch(error => {
        console.error('更新預約會員編號失敗:', error);
    });
}