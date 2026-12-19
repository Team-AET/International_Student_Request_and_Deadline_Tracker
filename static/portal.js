const theme = document.getElementById('theme');
const lang = document.getElementById('lang');
document.documentElement.classList.toggle('dark', localStorage.portalTheme === 'dark');
theme.onclick = () => {
  localStorage.portalTheme = document.documentElement.classList.toggle('dark') ? 'dark' : 'light';
};

document.querySelector('.reveal')?.addEventListener('click', event => {
  const input = document.getElementById('password');
  input.type = input.type === 'password' ? 'text' : 'password';
  event.target.textContent = translate(input.type === 'text' ? 'Hide password' : 'Show password');
});
document.querySelectorAll('[data-confirm]').forEach(el => {
  el.addEventListener(el.tagName === 'FORM' ? 'submit' : 'click', event => {
    if (!confirm(translate(el.dataset.confirm))) event.preventDefault();
  });
});
const labels = {
  'SIE Request & Deadline Tracker':'国际学生事务与截止日期管理', 'School of International Education':'国际教育学院',
  'Requests and permit deadlines in one place':'在线办理申请，及时查看证件到期提醒',
  'For international students and the SIE office at Zhengzhou University.':'郑州大学国际学生与国际教育学院服务平台',
  'Submit requests online, without visiting the office':'网上提交申请，无需到办公室',
  'Follow each request from Submitted to Ready for pickup':'随时查看申请进度',
  'Get a warning 60 days before your residence permit expires':'居留许可到期前60天提醒',
  'Choose your portal':'选择登录身份','Select your account type to continue.':'请选择您的账户类型。',
  'Student':'学生','Staff member':'教职工','Requests, documents and deadlines':'申请、材料与截止日期',
  'Student records and approvals':'学生档案与申请审批','Student login':'学生登录','Staff login':'教职工登录',
  '← Change account type':'← 切换身份','Student ID or username':'学号或用户名','Username':'用户名',
  'Password':'密码','Log in':'登录','Log out':'退出登录','Show password':'显示密码','Hide password':'隐藏密码',
  'Forgot password?':'忘记密码？','Dashboard':'工作台','Students':'学生管理','Requests':'申请管理',
  'Reports':'报表','My requests':'我的申请','My profile':'个人资料','New request':'新建申请',
  'Deadlines':'截止日期','Announcements':'公告','Notifications':'通知','Mark all as read':'全部标为已读',
  'Request breakdown':'申请状态分布','Student profile':'学生档案','Full name':'姓名','Student ID':'学号',
  'Nationality':'国籍','Sex':'性别','Passport number':'护照号码','Phone number':'电话号码','Email address':'电子邮箱',
  'Date of birth':'出生日期','Department':'院系','Major':'专业','Degree level':'学历层次','Admission year':'入学年份',
  'Expected graduation':'预计毕业日期','Dormitory / room':'宿舍与房间号','Passport expiry':'护照到期日',
  'Visa expiry':'签证到期日','Insurance expiry':'保险到期日','Permit expiry date':'居留许可到期日',
  'Save profile':'保存资料','Documents':'材料','Request history':'申请记录','Search students':'搜索学生',
  'Search':'搜索','Clear':'清除','Add a student':'添加学生','Add student':'添加学生','Starting password':'初始密码',
  'Current students':'在校学生','Graduated students':'已毕业学生','Supporting documents':'证明材料',
  'Passport':'护照','Residence permit':'居留许可','Certificate':'证书','Other file':'其他材料','(optional)':'（选填）',
  'Type':'类型','Status':'状态','Date':'日期','Request type':'申请类型','Choose a type':'请选择类型',
  'Note for the SIE office':'给学院的留言','Additional supporting file':'补充证明材料','Submit request':'提交申请',
  'Cancel':'取消','Cancel request':'撤回申请','Resubmit':'重新提交','All requests':'所有申请',
  'Total requests':'申请总数','Submitted':'已提交','In review':'审核中','Approved':'已批准','Rejected':'未通过',
  'Ready for pickup':'待领取','Completed':'已完成','Documents required':'待补充材料','Cancelled':'已撤回',
  'Save changes':'保存修改','Update request':'更新申请','Details':'详情','Filter':'筛选','Verify':'核实',
  'Reject':'拒绝','Title':'标题','Message':'正文','Due date':'截止日期','Post announcement':'发布公告',
  'Add deadline':'添加截止日期','Publish to all students':'发布给全体学生','Back to my requests':'返回我的申请',
  'Residence permit renewal':'居留许可延期','Study certificate':'在读证明','Leave or travel approval':'请假或出行审批',
  'Transcript':'成绩单','Other':'其他','Requests and residence permit deadlines of current students.':'在校学生的申请及居留许可截止日期。',
  'Request details':'申请详情','Staff comment':'教职工意见','Last updated':'最近更新'
};
Object.assign(labels, {
  "Home":"首页","Check your input and reload the form.":"请检查输入并重新加载表单。","Your account cannot access this page.":"您的账户无权访问此页。",
  "This record is unavailable.":"无法查看该记录。","The record has changed. Refresh before trying again.":"记录已更改，请刷新后重试。",
  "Upload up to four files of 5 MB each.":"最多上传4个文件，每个限5 MB。","Too many attempts. Try again in five minutes.":"尝试次数过多，请五分钟后重试。",
  "Permit expiry":"居留许可到期日","Passport expiry":"护照到期日","Back":"返回","Page":"页","Next page":"下一页","Previous page":"上一页",
  "Insurance expiry":"保险到期日","Visa expiry":"签证到期日","Expired":"已到期","No comment yet":"暂无留言",
  "login":"登录","admin":"管理","new_request":"新建申请","manage_request":"审批申请","download_document":"下载文件",
  "verify":"审核材料","preferences":"邮件设置","grant":"授予权限","revoke":"撤销权限","report":"导出报表","suspend":"停用","activate":"恢复",
  "update_permit":"更新居留许可","students":"学生管理","graduate_student":"标记毕业","restore_student":"恢复学生",
  "reset_student_password":"重置学生密码","change_password":"修改密码","profile":"学生档案","updates":"通知","respond":"回复申请",
  "Account access":"账户权限","Accounts, email delivery and activity history":"账户、邮件发送与操作历史","Action":"操作","Activity log":"操作日志",
  "Add new students each semester, and mark students as graduated when they finish.":"每学期添加新生，并将完成学业的学生标记为已毕业。",
  "Administration":"系统管理","All statuses":"所有状态","All students":"全部学生","All types":"全部类型","Back to dashboard":"返回工作台",
  "Calendar":"日历","Change password":"修改密码","Choose a new password that only you know.":"请设置只有您本人知道的新密码。",
  "Comment for the student":"给学生的留言","Comment from SIE":"学院留言","Contact the SIE office to verify your identity and request a reset.":"请联系国际教育学院核实身份并申请重置密码。",
  "Create staff account":"创建教职工账户","Create your first request":"提交第一份申请","Current password":"当前密码","Deadline list":"截止日期列表",
  "Delivery requires a configured mail server. Turning this off cancels pending emails. In-app alerts stay available.":"需配置邮件服务器才能发送邮件。关闭后将取消待发邮件，仍可查看站内通知。",
  "Document expiry dates and shared deadlines":"证件到期日与公共截止日期","Download":"下载","Email delivery":"邮件发送","Email me when a new notification arrives":"有新通知时发送电子邮件",
  "Email preferences":"邮件设置","Expiry date":"到期日期","Expiry reports include overdue documents and the next 60 days.":"到期报表包含已过期和未来60天内到期的证件。",
  "Go":"跳转","Graduated on":"毕业日期","Issued document (optional, after approval)":"签发文件（批准后可选）","Latest 200 events. Times use the server clock.":"最近200条记录，时间以服务器为准。",
  "Mark as graduated":"标记为已毕业","Month":"月份","My note":"我的备注","New (Submitted)":"新申请（已提交）","New password":"新密码","Next":"下月",
  "No active announcements.":"暂无有效公告。","No current students. Add the first one above.":"暂无在校学生，请在上方添加。",
  "No deadlines on this calendar.":"本月暂无截止日期。","No documents on file.":"暂无存档材料。",
  'No graduated students yet. Use "Mark as graduated" when a student finishes their studies.':"暂无毕业生，学生完成学业后请选择“标记为已毕业”。",
  "No new notifications.":"暂无新通知。","No requests match this filter.":"未找到符合条件的申请。","No requests yet.":"暂无申请。",
  "No upcoming deadlines.":"暂无临近的截止日期。","Not recorded":"未记录","Only users who opt in receive email. Messages contain no document or request details.":"仅向订阅用户发送邮件，邮件不包含证件或申请详情。",
  "Open":"查看","PDF, JPG or PNG · 5 MB per file. Previous versions are retained.":"支持 PDF、JPG 和 PNG，每个文件限5 MB。保留历史版本。",
  "PDF, JPG or PNG · Up to 4 files, 5 MB each":"支持 PDF、JPG 和 PNG，最多4个文件，每个限5 MB",
  "PDF, JPG or PNG · Up to 5 MB per file":"支持 PDF、JPG 和 PNG，每个文件限5 MB",
  "Permits expiring soon":"即将到期的居留许可","Previous":"上月","Repeat new password":"确认新密码","Reset password":"重置密码",
  "Reset student password":"重置学生密码","Resource":"资源","Restore":"恢复","Review comment":"审核意见","Role":"身份","Save date":"保存日期","Save preferences":"保存设置",
  "Skip to main content":"跳至主要内容","Software Project Management prototype, Zhengzhou University. Sample data only.":"郑州大学软件项目管理原型，仅使用示例数据。",
  "Staff dashboard":"教职工工作台","Student note":"学生备注","Temporary password":"临时密码","The SIE office reviews your request and updates its status here.":"国际教育学院将在此审核申请并更新状态。",
  "The student sees this comment next to the request. A reason is required when you reject.":"学生可查看此留言，拒绝申请时请说明原因。",
  "They can no longer log in. Their old requests stay in the records under Dashboard > Students: Graduated.":"毕业生无法登录，可在工作台筛选已毕业学生查看历史申请。",
  "Today":"今天","Track your requests to the SIE office and your residence permit deadline.":"跟踪向学院提交的申请及居留许可截止日期。",
  "Upload new documents":"上传新材料","Verify identity first. This signs the student out and requires a new password at next login.":"请先核实身份，学生将退出登录并在下次登录时设置新密码。",
  "You have no requests yet.":"您还没有提交申请。","Your account was created by SIE staff. Please choose your own password.":"您的账户由学院创建，请设置个人密码。",
  "3 to 30 lowercase letters, numbers, dots, dashes or underscores.":"使用3至30个小写字母、数字、点、连字符或下划线。",
  "SIE office staff":"国际教育学院教职工","Administrator":"管理员","Make admin":"授予管理权限","Remove admin":"撤销管理权限","Suspend":"停用","Activate":"启用",
  "Suspended":"已停用","Active":"正常","Change account access?":"确认更改账户权限？","SMTP configured":"已配置邮件服务","Local queue only":"仅使用本地队列",
  "Sending":"发送中","Sent":"已发送","Pending":"待发送","Expired":"已过期","Graduated":"已毕业","No student ID":"暂无学号","Pending verification":"待核实","Verified":"已核实",
  "All requests":"所有申请","By nationality":"按国籍统计","Monthly requests":"月度申请","Pending requests":"待处理申请","Passports due":"护照到期","Permits due":"居留许可到期",
  "Visa support letter":"签证支持信","Scholarship certificate":"奖学金证明","Dormitory request":"宿舍申请","Passport update":"护照更新","Internship approval":"实习审批","Graduation certificate":"毕业证书",
  "Mon":"周一","Tue":"周二","Wed":"周三","Thu":"周四","Fri":"周五","Sat":"周六","Sun":"周日","No comment yet":"暂无留言","Last update":"最后更新","Note":"备注","Issued document":"签发文件","Previous record":"历史记录",
  "Expires (optional)":"有效期至（选填）","Toggle dark mode":"切换深色模式","Main":"主菜单","Name, ID, department, nationality or passport":"姓名、学号、院系、国籍或护照号码",
  "Cancel this request?":"确定撤回本次申请？","Mark this student as graduated? They will no longer be able to log in.":"确认标记为毕业？该学生将无法登录。",
  "Wrong username or password.":"用户名或密码错误。","Enter a valid email address.":"请输入有效邮箱。","Preferences saved.":"邮件设置已保存。",
  "Staff account created.":"教职工账户已创建。","Profile saved.":"档案已保存。","Request submitted.":"申请已提交。","Permit expiry date saved.":"居留许可到期日已保存。",
  "Student profile updated":"学生档案已更新","Your password was changed.":"密码已修改。","Your current password is not correct.":"当前密码错误。",
  "Choose a password that is different from your current one.":"新密码不能与当前密码相同。","The two new passwords do not match.":"两次输入的密码不一致。",
  "Student ID already in use.":"该学号已被使用。","Username already taken.":"该用户名已被使用。","Enter valid dates.":"请输入有效日期。","Please enter a valid date.":"请输入有效日期。",
  "That date looks wrong. Check it against your residence permit.":"日期可能有误，请核对居留许可。","Attach the requested file.":"请附上所需文件。","Specify the missing documents.":"请说明缺少的材料。",
  "Please write the reason for rejecting this request in the comment.":"请在留言中说明拒绝原因。","Explain why the document was rejected.":"请说明拒绝材料的原因。",
  "Approve this request before issuing a document.":"请先批准申请再签发文件。","This account is closed because the student has graduated. Please contact the SIE office.":"该学生已毕业，账户已关闭，请联系学院。",
  "Password reset. The student must change it at next login.":"密码已重置，学生下次登录时必须修改密码。","Temporary password must have 8 to 128 characters.":"临时密码长度须为8至128个字符。",
  "Keep each field to 100 characters or fewer.":"每项最多100个字符。","Check the student's name.":"请核对学生姓名。","Check the name, username and temporary password.":"请检查姓名、用户名和临时密码。",
  "Please enter the student's full name (up to 100 characters).":"请输入学生全名（最多100个字符）。","Usernames need 3 to 30 characters: lowercase letters, numbers, dots, dashes or underscores.":"用户名需包含3至30个小写字母、数字、点、连字符或下划线。",
  "The new password needs 8 to 128 characters.":"新密码长度须为8至128个字符。","The starting password needs 8 to 128 characters.":"初始密码长度须为8至128个字符。",
  "Please choose a request type and keep the note to 1000 characters or fewer.":"请选择申请类型，备注最多1000个字符。","Please choose a valid status and keep the comment to 1000 characters or fewer.":"请选择有效状态，留言最多1000个字符。",
  "At least 8 characters.":"至少8个字符。","At least 8 characters. The student can change it after logging in.":"至少8个字符，学生登录后可修改。",
  "Up to 1000 characters.":"最多1000个字符。","Permits expiring within 60 days":"60天内到期的居留许可","No permits expire in the next 60 days.":"未来60天内无居留许可到期。",
  "Red: the extension deadline (30 days before expiry) has already passed.":"红色表示已超过延期申请截止日（到期前30天）。","Save your expiry date to get a reminder 60 days before it.":"保存到期日，提前60天收到提醒。"
});

const chinese = localStorage.portalLanguage === 'zh';
function translate(text) {
  if (!chinese) return text;
  const key = text.trim().replace(/\s+/g,' ');
  if (Object.hasOwn(labels,key)) return labels[key];
  if (key.startsWith('● ')) return '● ' + translate(key.slice(2));
  return key.replace(/^Welcome, (.+)$/, '欢迎，$1')
    .replace(/^(\d+) days? left$/, '剩余 $1 天').replace(/^(\d+) total$/, '共 $1 条')
    .replace(/^(\d+) current, (\d+) graduated$/, '在校 $1 人，毕业 $2 人')
    .replace(/^Request history · /,'申请记录 · ').replace(/^Request #(\d+) updated\.$/,'申请 #$1 已更新。').replace(/^Request #/,'申请 #')
    .replace(/^Expires (.+)\. Apply for an extension by (.+)\.$/,'到期日 $1，请于 $2 前申请延期。')
    .replace(/^Expires (.+)\. The extension deadline was (.+)\.$/,'到期日 $1，延期截止日期为 $2。')
    .replace(/^Expired on (.+)\.$/,'已于 $1 到期。').replace(/^Expires /,'到期日 ')
    .replace(/^Your residence permit expired on (.+)\. Contact the SIE office today\.$/,'居留许可已于 $1 到期，请立即联系学院。')
    .replace(/^Your residence permit expires on (.+)\. Apply for an extension by (.+)\.$/,'居留许可将于 $1 到期，请于 $2 前申请延期。')
    .replace(/^Your residence permit expires on (.+)\. The extension deadline \((.+)\).*$/,'居留许可将于 $1 到期，延期截止日 $2 已过，请立即联系学院。')
    .replace(/^Download /,'下载 ').replace(/^The username (.+) is already taken\.$/,'用户名 $1 已被使用。')
    .replace(/^(.+) was added and can now log in as (.+)\.$/,'已添加 $1，可使用 $2 登录。')
    .replace(/^(.+) was marked as graduated.*$/,'$1 已标记为毕业，无法登录。').replace(/^(.+) was restored.*$/,'$1 已恢复登录权限。')
    .replace(/^(.+) must be a PDF, JPG or PNG.*$/,'请重新选择 PDF、JPG 或 PNG 文件。').replace(/^(.+) exceeds 5 MB.*$/,'文件超过5 MB，请重新选择。')
    .replace(/^Select up to (\d+) files for .*$/,'最多选择 $1 个文件。')
    .replace(/^A request that is .*cannot be changed to .*$/,'无法更改为该状态。')
    .replace(/^(.+) from (.+)$/,(_,type,name)=>Object.hasOwn(labels,type)?name+' · '+labels[type]:key)
    .split(' · ').map(part=>Object.hasOwn(labels,part)?labels[part]:part).join(' · ');
}

if (chinese) {
  document.documentElement.lang = 'zh';
  lang.textContent = 'EN';
  document.title = document.title.split(' | ').map(translate).join(' | ');
  document.querySelectorAll('option').forEach(el => { if (!el.hasAttribute('value')) el.value = el.textContent.trim(); });
  document.querySelectorAll('[placeholder],[title],[aria-label]').forEach(el => {
    for (const attr of ['placeholder','title','aria-label']) {
      if (el.hasAttribute(attr)) el.setAttribute(attr,translate(el.getAttribute(attr)));
    }
  });
  const walker = document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.parentElement.closest('script,svg,textarea,[translate="no"]') || !node.data.trim()) continue;
    const text = node.data.trim();
    node.data = node.data.replace(text,()=>translate(text));
  }
}
lang.onclick = () => {
  localStorage.portalLanguage = chinese ? 'en' : 'zh';
  location.reload();
};


// Local pagination preserves all server-side filters and form bindings.
document.querySelectorAll('table tbody').forEach(body => {
  const rows = Array.from(body.rows);
  if (rows.length <= 12) return;
  const controls = document.createElement('div');
  controls.className = 'actions';
  const previous = document.createElement('button');
  const next = document.createElement('button');
  const counter = document.createElement('span');
  previous.type = next.type = 'button';
  previous.className = next.className = 'btn btn-secondary';
  previous.textContent = translate('Previous page');
  next.textContent = translate('Next page');
  controls.append(previous, counter, next);
  body.closest('.table-wrap').after(controls);
  let page = 0;
  function show() {
    rows.forEach((row, index) => { row.hidden = Math.floor(index / 12) !== page; });
    counter.textContent = (page + 1) + ' / ' + Math.ceil(rows.length / 12);
    previous.disabled = page === 0;
    next.disabled = (page + 1) * 12 >= rows.length;
  }
  previous.onclick = () => { page--; show(); };
  next.onclick = () => { page++; show(); };
  show();
});
