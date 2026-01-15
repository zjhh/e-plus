/**
 * 回车键自动跳转下一个输入框功能
 * 在所有页面中自动启用
 */

document.addEventListener('DOMContentLoaded', function() {
    console.log('🚀 回车键导航功能已加载');
    
    // 获取所有可输入的元素
    function getInputElements() {
        return document.querySelectorAll('input[type="text"], input[type="number"], input[type="email"], input[type="tel"], input[type="date"], input[type="time"], textarea, select');
    }
    
    // 为所有输入元素添加回车键监听
    function bindEnterNavigation() {
        const inputs = getInputElements();
        console.log(`找到 ${inputs.length} 个输入元素`);
        
        inputs.forEach((input, index) => {
            // 移除之前绑定的事件，避免重复绑定
            input.removeEventListener('keydown', handleEnterKey);
            
            // 添加新的事件监听
            input.addEventListener('keydown', handleEnterKey);
            
            // 存储输入元素的索引
            input.setAttribute('data-input-index', index);
        });
    }
    
    // 处理回车键事件
    function handleEnterKey(event) {
        // 检查是否按下了回车键（keyCode 13 或 key === 'Enter'）
        if (event.key === 'Enter' || event.keyCode === 13) {
            // 阻止默认行为（如表单提交）
            event.preventDefault();
            
            const currentInput = event.target;
            const currentIndex = parseInt(currentInput.getAttribute('data-input-index'));
            
            console.log(`回车键被按下，当前索引: ${currentIndex}`);
            
            // 查找下一个输入元素
            const inputs = getInputElements();
            let nextIndex = currentIndex + 1;
            
            // 如果还有下一个输入元素
            if (nextIndex < inputs.length) {
                let nextInput = inputs[nextIndex];
                
                // 确保下一个元素是可见的和可编辑的
                while (nextIndex < inputs.length && !isElementVisibleAndEnabled(nextInput)) {
                    nextIndex++;
                    if (nextIndex < inputs.length) {
                        nextInput = inputs[nextIndex];
                    }
                }
                
                // 如果找到合适的下一个元素，则聚焦
                if (nextIndex < inputs.length && isElementVisibleAndEnabled(nextInput)) {
                    nextInput.focus();
                    
                    // 如果是文本输入框，选中所有文本
                    if (nextInput.tagName === 'INPUT' || nextInput.tagName === 'TEXTAREA') {
                        nextInput.select();
                    }
                    
                    console.log(`跳转到下一个输入元素:`, nextInput);
                } else {
                    console.log('没有找到合适的下一个输入元素');
                }
            } else {
                console.log('已经到达最后一个输入元素');
            }
        }
    }
    
    // 检查元素是否可见且可用
    function isElementVisibleAndEnabled(element) {
        if (!element) return false;
        
        // 检查元素是否被禁用
        if (element.disabled) return false;
        
        // 检查元素是否被隐藏
        const style = window.getComputedStyle(element);
        if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
            return false;
        }
        
        // 检查父元素是否被隐藏
        let parent = element.parentElement;
        while (parent) {
            const parentStyle = window.getComputedStyle(parent);
            if (parentStyle.display === 'none' || parentStyle.visibility === 'hidden') {
                return false;
            }
            parent = parent.parentElement;
        }
        
        return true;
    }
    
    // 动态监听新增的输入元素
    function observeNewInputs() {
        // 创建MutationObserver来监听DOM变化
        const observer = new MutationObserver(function(mutations) {
            let hasNewInputs = false;
            
            mutations.forEach(function(mutation) {
                mutation.addedNodes.forEach(function(node) {
                    if (node.nodeType === 1) { // 元素节点
                        // 检查是否添加了输入元素
                        const newInputs = node.querySelectorAll ? 
                            node.querySelectorAll('input[type="text"], input[type="number"], input[type="email"], input[type="tel"], input[type="date"], input[type="time"], textarea, select') : [];
                        
                        if (newInputs.length > 0 || 
                            (node.tagName && (node.tagName === 'INPUT' || node.tagName === 'TEXTAREA' || node.tagName === 'SELECT'))) {
                            hasNewInputs = true;
                        }
                    }
                });
            });
            
            // 如果有新的输入元素，重新绑定事件
            if (hasNewInputs) {
                console.log('检测到新的输入元素，重新绑定事件');
                setTimeout(bindEnterNavigation, 100); // 延迟执行，确保元素完全加载
            }
        });
        
        // 开始监听
        observer.observe(document.body, {
            childList: true,
            subtree: true
        });
        
        console.log('已启动动态输入元素监听');
    }
    
    // 初始化功能
    function initEnterNavigation() {
        bindEnterNavigation();
        observeNewInputs();
        
        console.log('✅ 回车键导航功能初始化完成');
    }
    
    // 页面加载完成后初始化
    initEnterNavigation();
    
    // 监听页面可见性变化，确保功能正常工作
    document.addEventListener('visibilitychange', function() {
        if (!document.hidden) {
            setTimeout(bindEnterNavigation, 100);
        }
    });
    
    // 提供手动重新绑定的函数，供其他脚本调用
    window.rebindEnterNavigation = function() {
        console.log('手动重新绑定回车键导航事件');
        bindEnterNavigation();
    };
    
});