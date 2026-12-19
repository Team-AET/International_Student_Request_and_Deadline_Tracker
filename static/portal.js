const theme = document.getElementById('theme');
const lang = document.getElementById('lang');
document.documentElement.classList.toggle('dark', localStorage.portalTheme === 'dark');
theme.onclick = () => {
  localStorage.portalTheme = document.documentElement.classList.toggle('dark') ? 'dark' : 'light';
};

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
if (localStorage.portalLanguage === 'zh') {
  document.documentElement.lang = 'zh';
  lang.textContent = 'EN';
  // Keep submitted values and user-authored text intact.
  document.querySelectorAll('h1,h2,h3,nav span,.brand-text > *,label,legend,button,summary,th,dt,option,.role span,.role small,.back,.stat span,.bar span,.pill,.optional,.account a span,.auth-panel li span,.auth-panel p,.muted,h2 a').forEach(el => {
    if (el.tagName === 'OPTION' && !el.hasAttribute('value')) el.value = el.textContent.trim();
    for (const node of el.childNodes) {
      if (node.nodeType !== Node.TEXT_NODE) continue;
      const text = node.data.trim();
      if (Object.hasOwn(labels,text)) node.data = node.data.replace(text,labels[text]);
    }
  });
}
lang.onclick = () => {
  localStorage.portalLanguage = localStorage.portalLanguage === 'zh' ? 'en' : 'zh';
  location.reload();
};
