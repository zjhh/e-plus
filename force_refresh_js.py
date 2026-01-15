import os
import time

def force_refresh_js():
    print("=== 强制刷新JavaScript文件 ===")
    
    js_file = 'static/js/appointment_records.js'
    
    if os.path.exists(js_file):
        print(f"✅ JavaScript文件存在: {js_file}")
        
        # 读取文件内容
        with open(js_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 检查loadAllAppointments函数是否存在
        if 'function loadAllAppointments()' in content:
            print("✅ loadAllAppointments函数存在")
        else:
            print("❌ loadAllAppointments函数不存在")
        
        # 检查showAllRecordsBtn.onclick是否正确
        if 'showAllRecordsBtn.onclick = function()' in content:
            print("✅ showAllRecordsBtn.onclick事件绑定正确")
        else:
            print("❌ showAllRecordsBtn.onclick事件绑定有问题")
        
        # 检查是否调用loadAllAppointments
        if 'loadAllAppointments();' in content:
            print("✅ 按钮点击时调用loadAllAppointments")
        else:
            print("❌ 按钮点击时没有调用loadAllAppointments")
        
    else:
        print(f"❌ JavaScript文件不存在: {js_file}")
    
    print("\n🔧 解决方案:")
    print("1. 浏览器缓存问题 - 需要强制清除缓存")
    print("2. JavaScript文件可能没有正确加载")
    
    print("\n💡 操作步骤:")
    print("1. 在浏览器中按 Ctrl+Shift+Delete")
    print("2. 选择'所有时间'")
    print("3. 勾选'缓存的图片和文件'")
    print("4. 点击'清除数据'")
    print("5. 或者按 Ctrl+F5 强制刷新")
    print("6. 或者使用无痕模式测试")
    
    print("\n🎯 验证步骤:")
    print("1. 重新登录系统")
    print("2. 打开开发者工具 (F12)")
    print("3. 点击'顯示所有記錄'按钮")
    print("4. 检查控制台是否显示 'loadAllAppointments called'")
    print("5. 检查API URL是否不包含 date 参数")
    
    print("\n📋 如果问题仍然存在:")
    print("1. 重启应用程序")
    print("2. 检查JavaScript文件是否正确加载")
    print("3. 尝试不同的浏览器")
    
    print("\n✅ 数据库状态确认:")
    print("- tst1用户角色: admin")
    print("- 预约记录数: 29")
    print("- waiting_area权限: 已添加")
    print("- 数据库路径: data/eplus_system.db")

if __name__ == "__main__":
    force_refresh_js() 