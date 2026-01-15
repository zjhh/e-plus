// 修復下拉菜單邊框問題
document.addEventListener('DOMContentLoaded', function() {
    // 監聽所有下拉菜單的顯示事件
    const observer = new MutationObserver(function(mutations) {
        mutations.forEach(function(mutation) {
            if (mutation.type === 'attributes' && mutation.attributeName === 'class') {
                const dropdown = mutation.target;
                if (dropdown.classList.contains('dropdown-menu') && dropdown.classList.contains('show')) {
                    // 強制設置邊框
                    dropdown.style.setProperty('border', '1px solid rgba(0, 0, 0, 0.15)', 'important');
                    dropdown.style.setProperty('border-radius', '0.375rem', 'important');
                    dropdown.style.setProperty('box-shadow', '0 0.5rem 1rem rgba(0, 0, 0, 0.15)', 'important');
                    dropdown.style.setProperty('overflow', 'hidden', 'important');
                }
            }
        });
    });

    // 監聽所有可能的下拉菜單元素
    document.querySelectorAll('.dropdown-menu').forEach(function(dropdown) {
        observer.observe(dropdown, {
            attributes: true,
            attributeFilter: ['class']
        });
    });

    // 監聽select元素的focus事件
    document.querySelectorAll('select').forEach(function(select) {
        select.addEventListener('focus', function() {
            setTimeout(function() {
                const dropdowns = document.querySelectorAll('.dropdown-menu.show');
                dropdowns.forEach(function(dropdown) {
                    dropdown.style.setProperty('border', '1px solid rgba(0, 0, 0, 0.15)', 'important');
                    dropdown.style.setProperty('border-radius', '0.375rem', 'important');
                    dropdown.style.setProperty('box-shadow', '0 0.5rem 1rem rgba(0, 0, 0, 0.15)', 'important');
                    dropdown.style.setProperty('overflow', 'hidden', 'important');
                });
            }, 10);
        });
    });

    // 監聽Bootstrap下拉菜單事件
    document.addEventListener('show.bs.dropdown', function(event) {
        const dropdown = event.target.querySelector('.dropdown-menu');
        if (dropdown) {
            setTimeout(function() {
                dropdown.style.setProperty('border', '1px solid rgba(0, 0, 0, 0.15)', 'important');
                dropdown.style.setProperty('border-radius', '0.375rem', 'important');
                dropdown.style.setProperty('box-shadow', '0 0.5rem 1rem rgba(0, 0, 0, 0.15)', 'important');
                dropdown.style.setProperty('overflow', 'hidden', 'important');
            }, 10);
        }
    });

    // 定期檢查並修復下拉菜單邊框
    setInterval(function() {
        const dropdowns = document.querySelectorAll('.dropdown-menu.show');
        dropdowns.forEach(function(dropdown) {
            // 強制設置邊框，不管當前狀態如何
            dropdown.style.setProperty('border', '1px solid rgba(0, 0, 0, 0.15)', 'important');
            dropdown.style.setProperty('border-radius', '0.375rem', 'important');
            dropdown.style.setProperty('box-shadow', '0 0.5rem 1rem rgba(0, 0, 0, 0.15)', 'important');
            dropdown.style.setProperty('overflow', 'hidden', 'important');
            dropdown.style.setProperty('outline', '1px solid rgba(0, 0, 0, 0.15)', 'important');
        });
    }, 50); // 更頻繁的檢查

    // 監聽所有select元素的點擊事件
    document.addEventListener('click', function(event) {
        if (event.target.tagName === 'SELECT') {
            setTimeout(function() {
                const dropdowns = document.querySelectorAll('.dropdown-menu.show');
                dropdowns.forEach(function(dropdown) {
                    dropdown.style.setProperty('border', '1px solid rgba(0, 0, 0, 0.15)', 'important');
                    dropdown.style.setProperty('border-radius', '0.375rem', 'important');
                    dropdown.style.setProperty('box-shadow', '0 0.5rem 1rem rgba(0, 0, 0, 0.15)', 'important');
                    dropdown.style.setProperty('overflow', 'hidden', 'important');
                    dropdown.style.setProperty('outline', '1px solid rgba(0, 0, 0, 0.15)', 'important');
                });
            }, 10);
        }
    });
}); 