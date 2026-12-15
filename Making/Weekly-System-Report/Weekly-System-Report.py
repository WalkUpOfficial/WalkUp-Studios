import WalkUpDataBase
import WalkUpTools

WalkUpTools.__init__()

Reports = WalkUpDataBase.DataBase(WalkUpTools.file.Self_dir()+'\\Reports', log=True)

# Reports.add(['日期\\选项', '关机次数', '开机次数', 'Weixin', 'QQ'])

Reports.open_with_system()

Reports.push()