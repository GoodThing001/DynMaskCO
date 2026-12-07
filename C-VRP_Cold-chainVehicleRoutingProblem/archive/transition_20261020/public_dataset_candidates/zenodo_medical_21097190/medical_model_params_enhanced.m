function params = medical_model_params_enhanced()
% 医疗冷链模型参数 - 增强版
    
    %% 车辆参数
    params.Q_vehicle_unit = 0.1;        % 定义Excel单位换算 (0.1T/单位)
    params.Q_vehicle_ton = 30;          % 定义实际吨位需求 (30T)
    params.Q_vehicle = params.Q_vehicle_ton / params.Q_vehicle_unit; % 自动计算 = 300
    params.D_max = 200;             % 最大行驶里程 (km)
    params.vehicle_speed = 60;      % 车辆速度 (km/h)
    
    %% 成本参数
    params.alpha = 170;             % 车辆固定成本 (元/辆)
    params.p_oil = 5.56;            % 单位油价 (元/L)
    params.tau = 30;                % 碳税 (元/kg)
    params.omega = 2.629;           % 碳排放因子 (kg/L)
    
    %% 制冷相关参数
    params.eta_0 = 0.18;            % 空载燃料消耗系数
    params.eta_star = 0.41;         % 满载燃料消耗系数
    params.delta_0 = 0;             % 空载制冷系数
    params.delta_star = 30;         % 满载制冷系数
    
    %% 医疗产品参数
    params.p_medical = 1800;        % 医疗产品单价 (元/件)
    params.mu = 0.0001;             % 货损率参数
    
    %% 时间窗惩罚参数
    params.a1 = 30;                 % 早到惩罚系数
    params.a2 = 60;                 % 晚到惩罚系数
    params.b = 10;                  % 严重迟到惩罚系数
    
    %% 算法参数
    params.pop_size = 200;          % 种群大小
    params.max_gen = 50;            % 最大迭代次数
    params.M = 2;                   % 目标函数个数
    params.V = 67;                  % 决策变量维度
    params.tournament_size = 3;     % 锦标赛选择规模
    params.crossover_rate = 0.85;   % 交叉概率
    params.mutation_adaptive = true; % 是否使用自适应变异
    params.mutation_init = 0.20;    % 初始变异率
    params.mutation_min = 0.1;      % 最小变异率
    params.mutation_decay = 0.95;   % 变异率衰减系数
    params.mutation_rate = 0.1;     % 固定变异率
    
    %% 搜索策略参数
    params.local_search_rate = 0.3;   % 局部搜索概率
    params.local_search_gen = 5;      % 开始局部搜索的代数
    params.crowding_factor = 2.0;     % 拥挤度因子
    params.elitism_rate = 0.15;       % 精英保留比例
    params.repair_probability = 0.8;  % 修复概率
    params.penalty_factor = 500;      % 惩罚因子
    params.random_immigration_rate = 0.1;  % 随机移民率
    params.restart_detection = true;  % 是否检测重启
    params.restart_generations = 15;  % 重启检测代数间隔
    
    %% 医疗冷链特有参数
    params.ELT_default = 4;          % 最早期望到达时间 (小时)
    params.missing_customer_penalty = 1000;  % 遗漏客户惩罚
    params.balance_weight = 0.5;     % 均衡性惩罚权重
end