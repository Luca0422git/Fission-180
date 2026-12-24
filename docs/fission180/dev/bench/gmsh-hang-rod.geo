// geo file for meshing with Gmsh meshing software created by FreeCAD

// enable multi-core processing
General.NumThreads = 1;

// open brep geometry
Merge "SimModel_Geometry.brep";

// group data
Physical Line("Edge1") = {1};
Physical Line("Edge10") = {10};
Physical Line("Edge11") = {11};
Physical Line("Edge12") = {12};
Physical Line("Edge13") = {13};
Physical Line("Edge14") = {14};
Physical Line("Edge15") = {15};
Physical Line("Edge16") = {16};
Physical Line("Edge17") = {17};
Physical Line("Edge2") = {2};
Physical Line("Edge3") = {3};
Physical Line("Edge4") = {4};
Physical Line("Edge5") = {5};
Physical Line("Edge6") = {6};
Physical Line("Edge7") = {7};
Physical Line("Edge8") = {8};
Physical Line("Edge9") = {9};
Physical Surface("Face1") = {1};
Physical Surface("Face2") = {2};
Physical Surface("Face3") = {3};
Physical Surface("Face4") = {4};
Physical Surface("Face5") = {5};
Physical Surface("Face6") = {6};
Physical Surface("Face7") = {7};
Physical Surface("Face8") = {8};
Physical Surface("Face9") = {9};
Physical Volume("Solid1") = {1};

// Characteristic Length
// no boundary layer settings for this mesh
// min, max Characteristic Length
Mesh.CharacteristicLengthMax = 3.3;
Mesh.CharacteristicLengthMin = 0.19187090536939885;
Mesh.MeshSizeFromCurvature = 12; // number of elements per 2*pi radians, 0 to deactivate

// Fission 180: local mesh controls
Field[101] = Distance;
Field[101].CurvesList = {4, 11, 13, 5};
Field[101].Sampling = 40;
Field[102] = Threshold;
Field[102].InField = 101;
Field[102].SizeMin = 3.0;
Field[102].SizeMax = 3.3;
Field[102].DistMin = 6.0;
Field[102].DistMax = 9.0;
Field[103] = Ball;
Field[103].XCenter = 3.8353;
Field[103].YCenter = -3.3397;
Field[103].ZCenter = 12.0394;
Field[103].Radius = 3.121063770854493;
Field[103].Thickness = 2.675787245829101;
Field[103].VIn = 0.6242127541708986;
Field[103].VOut = 3.3;
Field[104] = Ball;
Field[104].XCenter = 3.8353;
Field[104].YCenter = -3.3397;
Field[104].ZCenter = 12.0394;
Field[104].Radius = 2.6105260319713337;
Field[104].Thickness = 2.777894793605733;
Field[104].VIn = 0.5221052063942667;
Field[104].VOut = 3.3;
Field[105] = Ball;
Field[105].XCenter = -3.5355;
Field[105].YCenter = -3.5355;
Field[105].ZCenter = 12.5;
Field[105].Radius = 2.6105260319713337;
Field[105].Thickness = 2.777894793605733;
Field[105].VIn = 0.5221052063942667;
Field[105].VOut = 3.3;
Field[106] = Ball;
Field[106].XCenter = 0.6526;
Field[106].YCenter = 4.9572;
Field[106].ZCenter = 12.5;
Field[106].Radius = 3.8161816212544206;
Field[106].Thickness = 2.536763675749116;
Field[106].VIn = 0.7632363242508842;
Field[106].VOut = 3.3;
Field[107] = Ball;
Field[107].XCenter = 4.6194;
Field[107].YCenter = 1.9134;
Field[107].ZCenter = 12.5;
Field[107].Radius = 2.110579959063387;
Field[107].Thickness = 2.8778840081873223;
Field[107].VIn = 0.4221159918126774;
Field[107].VOut = 3.3;
Field[108] = Ball;
Field[108].XCenter = -0.0;
Field[108].YCenter = -5.0;
Field[108].ZCenter = 12.5;
Field[108].Radius = 3.349068719452617;
Field[108].Thickness = 2.6301862561094764;
Field[108].VIn = 0.6698137438905234;
Field[108].VOut = 3.3;
Field[109] = Ball;
Field[109].XCenter = 5.1587;
Field[109].YCenter = -0.6343;
Field[109].ZCenter = 11.8043;
Field[109].Radius = 4.018655241794199;
Field[109].Thickness = 2.4962689516411602;
Field[109].VIn = 0.8037310483588398;
Field[109].VOut = 3.3;
Field[110] = Ball;
Field[110].XCenter = -5.0;
Field[110].YCenter = 0.0;
Field[110].ZCenter = 12.5;
Field[110].Radius = 2.9884068017758376;
Field[110].Thickness = 2.702318639644832;
Field[110].VIn = 0.5976813603551675;
Field[110].VOut = 3.3;
Field[111] = Min;
Field[111].FieldsList = {102, 103, 104, 105, 106, 107, 108, 109, 110};
Background Field = 111;

// optimize the mesh
Mesh.Optimize = 1;
Mesh.OptimizeNetgen = 1;
// High-order meshes optimization (0=none, 1=optimization, 2=elastic+optimization, 3=elastic, 4=fast curving)
Mesh.HighOrderOptimize = 0;

// mesh order
Mesh.ElementOrder = 2;
Mesh.SecondOrderLinear = 0; // Second order nodes are created by linear interpolation instead by curvilinear

// mesh algorithm, only a few algorithms are usable with 3D boundary layer generation
// 2D mesh algorithm (1=MeshAdapt, 2=Automatic, 5=Delaunay, 6=Frontal, 7=BAMG, 8=DelQuad, 9=Packing Parallelograms, 11=Quasi-structured Quad)
Mesh.Algorithm = 2;
// 3D mesh algorithm (1=Delaunay, 2=New Delaunay, 4=Frontal, 7=MMG3D, 9=R-tree, 10=HTX)
Mesh.Algorithm3D = 1;

// subdivision algorithm
Mesh.SubdivisionAlgorithm = 0;

// incomplete second order elements
Mesh.SecondOrderIncomplete = 0;

// meshing
Mesh  3;

// save
// For each group save not only the elements but the nodes too.;
Mesh.SaveGroupsOfNodes = 1;
// Needed for Group meshing too, because for one material there is no group defined;
// Ignore Physical definitions and save all elements;
Mesh.SaveAll = 1;
Save "SimModel_Mesh.unv";


// **********************************************************************
// Gmsh documentation:
// https://gmsh.info/doc/texinfo/gmsh.html#Mesh
//
// We do not check if something went wrong, like negative jacobians etc. You can run Gmsh manually yourself: 
//
// to see full Gmsh log, run in bash:
// /home/user/Fission-180/.fission180-cache/freecad/squashfs-root/usr//bin/gmsh - /tmp/fission180_sim_1y1keq85/shape2mesh.geo
//
// to run Gmsh and keep file in Gmsh GUI (with log), run in bash:
// /home/user/Fission-180/.fission180-cache/freecad/squashfs-root/usr//bin/gmsh /tmp/fission180_sim_1y1keq85/shape2mesh.geo
